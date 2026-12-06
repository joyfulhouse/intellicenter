"""Tests for the intellicenter_reconnected event (pyintellicenter #132)."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from pyintellicenter import (
    ICBaseController,
    ICConnectionError,
    ICModelController,
    ICSystemInfo,
)
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)

from custom_components.intellicenter.const import DOMAIN, EVENT_RECONNECTED
from custom_components.intellicenter.diagnostics import (
    async_get_config_entry_diagnostics,
)


@pytest.fixture
def transport() -> Generator[None]:
    """Mock network operations while keeping library startup/retry/stop real."""

    async def connect(controller: ICBaseController) -> None:
        controller._connection = MagicMock(connected=True)
        controller._connection.disconnect = AsyncMock()
        controller._system_info = ICSystemInfo(
            "SYS01",
            {
                "SNAME": "System",
                "PROPNAME": "Test Pool",
                "VER": "1.064",
                "MODE": "ENGLISH",
            },
        )

    with (
        patch.object(ICBaseController, "start", connect),
        patch.object(
            ICModelController,
            "get_all_objects",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch.object(
            ICModelController,
            "send_cmd",
            new_callable=AsyncMock,
            return_value={"objectList": []},
        ),
    ):
        yield


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="panel-1", data={CONF_HOST: "192.0.2.1"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.usefixtures("transport")
async def test_reconnect_fires_event_with_outage(hass: HomeAssistant) -> None:
    """A disconnect followed by a reconnect reports the outage once."""
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    handler = coordinator._handler
    events = async_capture_events(hass, EVENT_RECONNECTED)
    clock = MagicMock()

    with patch("custom_components.intellicenter.coordinator.time", clock):
        clock.monotonic.return_value = 1000.0
        handler._on_disconnect(coordinator.controller, ICConnectionError("lost"))
        # A second disconnect path for the same dead link keeps the first start.
        clock.monotonic.return_value = 1100.0
        handler._on_disconnect(coordinator.controller, None)
        clock.monotonic.return_value = 1723.46
        handler.on_reconnected(coordinator.controller)
    await hass.async_block_till_done()

    assert len(events) == 1
    data = events[0].data
    assert data["config_entry_id"] == entry.entry_id
    assert data["outage_seconds"] == 723.5
    assert data["disconnected_at"] is not None
    assert data["reconnected_at"] >= data["disconnected_at"]
    assert coordinator.last_outage == dict(data)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["connection_state"]["last_outage"] == dict(data)

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.usefixtures("transport")
async def test_reconnect_without_observed_disconnect(hass: HomeAssistant) -> None:
    """A reconnect with no recorded disconnect still fires, with unknown outage."""
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    events = async_capture_events(hass, EVENT_RECONNECTED)

    coordinator._handler.on_reconnected(coordinator.controller)
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data["disconnected_at"] is None
    assert events[0].data["outage_seconds"] is None
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.usefixtures("transport")
async def test_initial_connect_fires_no_event(hass: HomeAssistant) -> None:
    """Setup is not an outage: no event and no recorded outage."""
    events = async_capture_events(hass, EVENT_RECONNECTED)
    entry = await _setup(hass)
    assert events == []
    assert entry.runtime_data.last_outage is None
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["connection_state"]["last_outage"] is None
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.usefixtures("transport")
async def test_stopped_handler_disconnect_opens_no_outage(hass: HomeAssistant) -> None:
    """A disconnect delivered after stop does not start an outage."""
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    handler = coordinator._handler
    assert await hass.config_entries.async_unload(entry.entry_id)
    handler._on_disconnect(coordinator.controller, None)
    assert handler._outage_started is None
