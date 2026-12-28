"""Sign in again when SmartFilterPro rejects the stored refresh token (reauth)."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.smartfilterpro.const import DOMAIN

from .test_config_flow import PROD_TOKEN_URL, TOKENS, my_home_assistant  # noqa: F401

OLD = {
    "user_id": "user-apple",
    "hvac_id": "hv-1",
    "hvac_uid": "hv-1",
    "environment": "production",
    "api_base": "https://smartfilterpro.com",
    "climate_entity_id": "climate.living_room",
    "access_token": "access-old",
    "refresh_token": "refresh-rejected",
    "expires_at": 1_700_000_000,
    "core_token": "core-old",
    "core_token_exp": 1_700_000_000,
}


@pytest.fixture(autouse=True)
def no_setup():
    """The reload after reauth must not start polling or talk to Core."""
    with patch("custom_components.smartfilterpro.async_setup_entry", return_value=True), \
         patch("custom_components.smartfilterpro.async_unload_entry", return_value=True):
        yield


async def sign_in_again(hass: HomeAssistant, entry: MockConfigEntry, implementation: str = DOMAIN):
    entry.async_start_reauth(hass)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1 and flows[0]["step_id"] == "reauth_confirm"
    flow_id = flows[0]["flow_id"]
    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "pick_implementation"
    result = await hass.config_entries.flow.async_configure(flow_id, {"implementation": implementation})
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    from urllib.parse import parse_qs, urlparse
    query = {k: v[0] for k, v in parse_qs(urlparse(result["url"]).query).items()}
    state = config_entry_oauth2_flow._decode_jwt(hass, query["state"])
    await hass.config_entries.flow.async_configure(flow_id, {"code": "code-2", "state": state})
    return await hass.config_entries.flow.async_configure(flow_id)


def _entry(hass: HomeAssistant, **data) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-apple_hv-1", data={**OLD, **data},
                            title="SmartFilterPro — Living Room")
    entry.add_to_hass(hass)
    return entry


async def test_reauth_replaces_the_tokens_and_keeps_the_thermostat(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(PROD_TOKEN_URL, json={"status": "success", "response": TOKENS})
    entry = _entry(hass)
    result = await sign_in_again(hass, entry)

    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.data["access_token"] == "access-1" and entry.data["refresh_token"] == "refresh-1"
    assert entry.data["expires_at"] > 1_700_000_000
    assert entry.data["core_token"] == "core-1" and entry.data["core_token_exp"] == 1795000000
    # The thermostat and the climate entity are kept; no second entry.
    assert entry.data["hvac_id"] == "hv-1" and entry.data["climate_entity_id"] == "climate.living_room"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_reauth_without_a_core_token_drops_the_old_one(hass: HomeAssistant, aioclient_mock):
    tokens = {k: v for k, v in TOKENS.items() if not k.startswith("core_token")}
    aioclient_mock.post(PROD_TOKEN_URL, json={"status": "success", "response": tokens})
    entry = _entry(hass)
    result = await sign_in_again(hass, entry)
    assert result["reason"] == "reauth_successful"
    assert "core_token" not in entry.data and "core_token_exp" not in entry.data


async def test_reauth_with_another_account_is_refused(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(PROD_TOKEN_URL, json={"status": "success", "response": {**TOKENS, "user_id": "someone-else"}})
    entry = _entry(hass)
    result = await sign_in_again(hass, entry)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_account_mismatch"
    assert entry.data["refresh_token"] == "refresh-rejected"


async def test_reauth_in_the_other_environment_is_refused(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(PROD_TOKEN_URL, json={"status": "success", "response": TOKENS})
    entry = _entry(hass, environment="dev")
    result = await sign_in_again(hass, entry)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_environment_mismatch"
    assert entry.data["access_token"] == "access-old"
