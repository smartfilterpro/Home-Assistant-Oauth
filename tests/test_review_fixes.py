"""Reset button, send_now and hass.data behaviour asked for in the HACS review."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.smartfilterpro import SEND_NOW, async_setup
from custom_components.smartfilterpro.auth import REAUTH_PENDING
from custom_components.smartfilterpro.button import SmartFilterProResetButton
from custom_components.smartfilterpro.const import DOMAIN

RESET_URL = "https://smartfilterpro.com/api/1.1/wf/ha_reset_filter"
DATA = {
    "user_id": "user-apple",
    "hvac_id": "hv-1",
    "api_base": "https://smartfilterpro.com",
    "access_token": "access-1",
    "refresh_token": "refresh-1",
    "expires_at": 4_000_000_000,
}


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    e = MockConfigEntry(domain=DOMAIN, data=DATA, title="SmartFilterPro — Living Room")
    e.add_to_hass(hass)
    return e


@pytest.fixture
def coord(hass: HomeAssistant, entry: MockConfigEntry):
    c = AsyncMock()
    c.data = {}
    hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, {})["status_coord"] = c
    return c


async def test_reset_refreshes_the_sensors(hass: HomeAssistant, entry, coord, aioclient_mock):
    aioclient_mock.post(RESET_URL, json={"status": "success"})
    await SmartFilterProResetButton(hass, entry).async_press()
    assert coord.async_request_refresh.await_count >= 1


async def test_early_401_forces_a_refresh_and_retries(hass: HomeAssistant, entry, coord, aioclient_mock):
    replies = iter([{"status": 401}, {"status": "success"}])

    async def reply(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
        return AiohttpClientMockResponse(method, url, json=next(replies))

    aioclient_mock.post(RESET_URL, side_effect=reply)
    with patch("custom_components.smartfilterpro.auth.SfpAuth.force_refresh", AsyncMock(return_value=True)) as fr:
        await SmartFilterProResetButton(hass, entry).async_press()
    assert fr.await_count == 1 and aioclient_mock.call_count == 2
    assert coord.async_request_refresh.await_count >= 1


async def test_a_reset_that_fails_is_reported(hass: HomeAssistant, entry, coord, aioclient_mock):
    aioclient_mock.post(RESET_URL, json={"status": 401})
    with patch("custom_components.smartfilterpro.auth.SfpAuth.force_refresh", AsyncMock(return_value=True)):
        with pytest.raises(HomeAssistantError):
            await SmartFilterProResetButton(hass, entry).async_press()
    coord.async_request_refresh.assert_not_awaited()


async def test_a_server_error_is_reported(hass: HomeAssistant, entry, coord, aioclient_mock):
    aioclient_mock.post(RESET_URL, status=500, text="oops")
    with pytest.raises(HomeAssistantError):
        await SmartFilterProResetButton(hass, entry).async_press()


async def test_reset_while_signed_out_asks_to_sign_in(hass: HomeAssistant, entry, coord, aioclient_mock):
    hass.data[REAUTH_PENDING] = {entry.entry_id}
    with pytest.raises(HomeAssistantError, match="Sign in again"):
        await SmartFilterProResetButton(hass, entry).async_press()
    assert aioclient_mock.call_count == 0


async def test_send_now_sends_for_every_thermostat(hass: HomeAssistant):
    await async_setup(hass, {})
    first, second = AsyncMock(), AsyncMock()
    hass.data[DOMAIN] = {"a": {SEND_NOW: first}, "b": {SEND_NOW: second}, "c": {"status_coord": object()}}
    await hass.services.async_call(DOMAIN, "send_now", {}, blocking=True)
    assert first.await_count == 1 and second.await_count == 1


async def test_send_now_keeps_going_when_one_thermostat_fails(hass: HomeAssistant):
    await async_setup(hass, {})
    broken, fine = AsyncMock(side_effect=RuntimeError("boom")), AsyncMock()
    hass.data[DOMAIN] = {"a": {SEND_NOW: broken}, "b": {SEND_NOW: fine}}
    await hass.services.async_call(DOMAIN, "send_now", {}, blocking=True)
    assert fine.await_count == 1


async def test_setup_keeps_the_sensor_platforms_status_coordinator(hass: HomeAssistant, entry):
    """The sensor platform stores status_coord while the platforms load; setup must not wipe it."""
    from custom_components.smartfilterpro import STORAGE_KEY, async_setup_entry, async_unload_entry

    marker = object()

    async def forward(e, platforms):
        hass.data[DOMAIN][e.entry_id]["status_coord"] = marker

    with patch.object(hass.config_entries, "async_forward_entry_setups", side_effect=forward), \
         patch.object(hass.config_entries, "async_unload_platforms", AsyncMock(return_value=True)):
        assert await async_setup_entry(hass, entry)
        data = hass.data[DOMAIN][entry.entry_id]
        assert data["status_coord"] is marker and STORAGE_KEY in data
        assert await async_unload_entry(hass, entry)
