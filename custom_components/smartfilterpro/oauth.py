"""Sign in with SmartFilterPro: OAuth authorization code + PKCE.

Home Assistant's own OAuth helper (config_entry_oauth2_flow) runs the flow:
it opens SmartFilterPro's hub_connect page, where the user signs in however
they signed up (Apple, Google or email). This module supplies what is
SmartFilterPro-specific:

  - the hub_connect / hub_token addresses for each environment;
  - PKCE (S256): a verifier made per flow, kept in memory until the swap and
    never sent anywhere but hub_token;
  - the swap itself: hub_token takes JSON (code, code_verifier,
    redirect_uri, client) and answers like Bubble always does, wrapped in
    {"response": {...}}, with {"error": "invalid_grant"} when it refuses.
  - where the browser comes back to: this Home Assistant's own address
    (CALLBACK_PATH), not https://my.home-assistant.io/redirect/oauth.
    On a phone the sign-in opens in Safari while the Home Assistant app
    keeps the setup dialog open. A my.home-assistant.io link makes iOS jump
    back into the app, which loads it in place of that dialog, so setup
    never finishes (and a second load shows "400: Bad Request"). Coming back
    to Home Assistant's own address keeps the callback in Safari; the
    dialog, still open in the app, moves on by itself, and Safari shows a
    page saying to go back to the app. My Home Assistant is the fallback
    when the address isn't known.

Token refresh after setup stays where it was (auth.py -> ha_refresh_token),
so config entries keep the same shape whichever way they were created.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import logging
import secrets
from typing import Any

import aiohttp
import voluptuous as vol
from aiohttp import web
from homeassistant import data_entry_flow
from homeassistant.components import http
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from yarl import URL

from .const import (
    DOMAIN,
    ENVIRONMENTS,
    ENV_PRODUCTION,
    HUB_CONNECT_PATH,
    HUB_TOKEN_PATH,
    OAUTH_CLIENT_ID,
)

_LOGGER = logging.getLogger(__name__)

# hub_token returns expires_in; Home Assistant's helper requires it. If an
# older workflow leaves it out, assume an hour: auth.py refreshes early anyway.
DEFAULT_EXPIRES_IN = 3600

IMPLEMENTATION_NAMES = {
    ENV_PRODUCTION: "SmartFilterPro",
}

# Where hub_connect sends the browser back to on this Home Assistant.
CALLBACK_PATH = "/api/smartfilterpro/oauth/callback"
# The address the frontend reached Home Assistant at (HA's own helper reads it too).
HEADER_FRONTEND_BASE = "HA-Frontend-Base"
# PKCE verifiers by flow id, shared by every registration of the implementations
# (the config flow re-registers them each time it starts).
DATA_VERIFIERS = f"{DOMAIN}_oauth_verifiers"
DATA_VIEW = f"{DOMAIN}_oauth_view"


def implementation_domain(environment: str) -> str:
    """Key Home Assistant stores the implementation under (one per environment)."""
    return DOMAIN if environment == ENV_PRODUCTION else f"{DOMAIN}_{environment}"


def code_challenge(verifier: str) -> str:
    """PKCE S256: base64url(SHA-256(verifier)) without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def new_code_verifier() -> str:
    """64 random URL-safe characters (PKCE allows 43-128)."""
    return secrets.token_urlsafe(48)


class SmartFilterProImplementation(config_entry_oauth2_flow.LocalOAuth2Implementation):
    """hub_connect / hub_token for one SmartFilterPro environment."""

    def __init__(self, hass: HomeAssistant, environment: str) -> None:
        base = ENVIRONMENTS[environment]["api_base"].rstrip("/")
        super().__init__(
            hass,
            implementation_domain(environment),
            OAUTH_CLIENT_ID,
            "",  # no client secret: the integration's code is public, PKCE protects the code
            f"{base}{HUB_CONNECT_PATH}",
            f"{base}{HUB_TOKEN_PATH}",
        )
        self.environment = environment

    @property
    def _verifiers(self) -> dict[str, str]:
        return self.hass.data.setdefault(DATA_VERIFIERS, {})

    @property
    def redirect_uri(self) -> str:
        """This Home Assistant's own callback, at the address the app or browser is using."""
        req = http.current_request.get()
        base = req.headers.get(HEADER_FRONTEND_BASE) if req is not None else None
        if base and base.lower().startswith(("http://", "https://")):
            return f"{base.rstrip('/')}{CALLBACK_PATH}"
        return super().redirect_uri

    @property
    def name(self) -> str:
        return IMPLEMENTATION_NAMES.get(self.environment, f"SmartFilterPro ({self.environment} / test)")

    async def async_generate_authorize_url(self, flow_id: str) -> str:
        """hub_connect address: Home Assistant's state and redirect, plus client and PKCE."""
        url = await super().async_generate_authorize_url(flow_id)
        verifier = new_code_verifier()
        self._verifiers[flow_id] = verifier
        return str(
            URL(url).update_query(
                {
                    "client": OAUTH_CLIENT_ID,
                    "code_challenge": code_challenge(verifier),
                    "code_challenge_method": "S256",
                }
            )
        )

    async def async_resolve_external_data(self, external_data: Any) -> dict:
        """Swap the one-time code at hub_token for this installation's tokens.

        Raises aiohttp.ClientError on any refusal; Home Assistant's flow turns
        that into an "oauth_failed" abort. Nothing returned by hub_token is
        logged: on success it holds tokens.
        """
        state = external_data.get("state") or {}
        verifier = self._verifiers.pop(state.get("flow_id"), None)
        if not verifier:
            raise aiohttp.ClientError("this sign-in was started before Home Assistant restarted; start it again")

        payload = {
            "code": external_data["code"],
            "code_verifier": verifier,
            "redirect_uri": state.get("redirect_uri"),
            "client": OAUTH_CLIENT_ID,
        }
        session = async_get_clientsession(self.hass)
        async with session.post(self.token_url, json=payload, timeout=aiohttp.ClientTimeout(total=25)) as resp:
            if resp.status >= 400:
                raise aiohttp.ClientError(f"hub_token answered HTTP {resp.status}")
            try:
                data = await resp.json(content_type=None)
            except ValueError as err:
                raise aiohttp.ClientError("hub_token answered with something other than JSON") from err

        body = data.get("response", data) if isinstance(data, dict) else {}
        if not isinstance(body, dict) or not body.get("access_token"):
            reason = body.get("error") if isinstance(body, dict) else None
            raise aiohttp.ClientError(f"SmartFilterPro did not accept the sign-in ({reason or 'no tokens returned'})")

        token = dict(body)
        if token.get("expires_in") in (None, ""):
            token["expires_in"] = DEFAULT_EXPIRES_IN
        return token

    async def _async_refresh_token(self, token: dict) -> dict:
        # Not used: auth.py refreshes through ha_refresh_token and keeps the
        # tokens in the config entry's data, as it always has.
        raise NotImplementedError("SmartFilterPro tokens are refreshed by auth.py")


def async_register_implementations(hass: HomeAssistant) -> None:
    """One sign-in option per environment; Home Assistant asks which when there are several."""
    for environment in ENVIRONMENTS:
        config_entry_oauth2_flow.async_register_implementation(
            hass, DOMAIN, SmartFilterProImplementation(hass, environment)
        )
    if not hass.data.get(DATA_VIEW) and getattr(hass, "http", None) is not None:
        hass.http.register_view(SmartFilterProCallbackView())
        hass.data[DATA_VIEW] = True


def _decode_state(hass: HomeAssistant, raw: str) -> dict | None:
    """The state Home Assistant signed when the sign-in started, or None if it isn't genuine."""
    decode = getattr(config_entry_oauth2_flow, "_decode_jwt", None)
    if decode is not None:
        return decode(hass, raw)
    # Older/newer cores without the helper: read the payload. The flow id must
    # still be one of our pending sign-ins and the code must match our PKCE
    # verifier at hub_token, so a forged state gets nowhere.
    try:
        payload = raw.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError):
        return None
    return data if isinstance(data, dict) else None


class SmartFilterProCallbackView(http.HomeAssistantView):
    """Where hub_connect sends the browser back to: finish the step, then say where to go next."""

    requires_auth = False
    url = CALLBACK_PATH
    name = "api:smartfilterpro:oauth_callback"

    async def get(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app[http.KEY_HASS] if hasattr(http, "KEY_HASS") else request.app["hass"]
        state = _decode_state(hass, request.query.get("state", ""))
        flow_id = state.get("flow_id") if state else None
        if not flow_id:
            return _page("That sign-in link isn't valid", "Go back to Home Assistant and start adding SmartFilterPro again.", ok=False, status=400)
        if flow_id not in hass.data.get(DATA_VERIFIERS, {}):
            # Already finished (this page was loaded twice) or Home Assistant restarted since.
            return _page("Sign-in already received", "Go back to the Home Assistant app to finish setting up SmartFilterPro.", ok=True)

        user_input: dict[str, Any] = {"state": state}
        if "code" in request.query:
            user_input["code"] = request.query["code"]
        elif "error" in request.query:
            user_input["error"] = request.query["error"]
        else:
            return _page("Sign-in didn't finish", "Go back to Home Assistant and try again.", ok=False, status=400)

        try:
            await hass.config_entries.flow.async_configure(flow_id=flow_id, user_input=user_input)
        except (data_entry_flow.UnknownFlow, data_entry_flow.UnknownStep, vol.Invalid) as err:
            _LOGGER.info("SmartFilterPro sign-in came back for a setup that has moved on (%s)", type(err).__name__)
            return _page("Sign-in already received", "Go back to the Home Assistant app to finish setting up SmartFilterPro.", ok=True)

        if "error" in user_input:
            return _page("Sign-in was cancelled", "Go back to the Home Assistant app. You can start adding SmartFilterPro again from there.", ok=False)
        return _page("Signed in to SmartFilterPro", "Go back to the Home Assistant app to finish setting up.", ok=True)


def _page(title: str, detail: str, ok: bool, status: int = 200) -> web.Response:
    """A phone-sized page in SmartFilterPro's colours; no scripts or outside files."""
    mark, mark_bg = ("&#10003;", "#b5c989") if ok else ("!", "#e8b4a0")
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartFilterPro</title>
<style>
body{{margin:0;background:#f6f4ef;color:#2f383a;font:17px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
main{{max-width:440px;margin:0 auto;padding:48px 24px}}
.mark{{width:64px;height:64px;border-radius:50%;background:{mark_bg};font-size:34px;font-weight:700;display:flex;align-items:center;justify-content:center}}
h1{{font-size:26px;line-height:1.2;margin:24px 0 12px}}
p{{margin:0 0 16px}}
.back{{margin-top:28px;font-size:15px;color:#5a6366}}
</style></head><body><main>
<div class="mark">{mark}</div>
<h1>{html.escape(title, quote=False)}</h1>
<p>{html.escape(detail, quote=False)}</p>
<p class="back">On iPhone, tap <b>&#9664; Home Assistant</b> at the top left, or switch to the Home Assistant app. On a computer, you can close this tab.</p>
</main></body></html>"""
    return web.Response(text=body, content_type="text/html", status=status)
