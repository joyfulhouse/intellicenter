"""Test the Pentair IntelliCenter config flow."""

from collections.abc import AsyncGenerator
from unittest.mock import MagicMock, patch

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.discovery_flow import DiscoveryKey
from pyintellicenter import ICSystemInfo
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

from custom_components.intellicenter.const import (
    CONF_EVIDENCE_CAPTURE,
    CONF_KEEPALIVE_INTERVAL,
    CONF_RECONNECT_DELAY,
    CONF_ROUND_PUMP_POWER,
    CONF_TELEMETRY_ENABLED,
    CONF_TELEMETRY_INTERVAL,
    CONF_TRANSPORT,
    DEFAULT_TRANSPORT,
    DOMAIN,
    TRANSPORT_TCP,
    TRANSPORT_WEBSOCKET,
)

from tests.test_telemetry_reconciliation import FakeConnection

pytestmark = pytest.mark.asyncio


async def test_user_flow_success(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test successful user flow with manual entry."""
    # Start the flow
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    # Select manual entry
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"setup_method": "manual"},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "manual"

    # Enter IP address
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test Pool System"
    assert result["data"] == {
        CONF_HOST: "192.168.1.100",
        CONF_TRANSPORT: DEFAULT_TRANSPORT,
    }


async def test_user_flow_warns_about_known_issue_firmware(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Known-issue firmware shows a non-blocking warning before setup."""
    type(mock_controller.system_info).sw_version = property(lambda self: "IC: 2.006")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"setup_method": "manual"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.100"}
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "firmware_warning"
    assert result["description_placeholders"]["firmware"] == "IC: 2.006"
    assert "http" in result["description_placeholders"]["sources"]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test Pool System"
    assert result["data"] == {
        CONF_HOST: "192.168.1.100",
        CONF_TRANSPORT: DEFAULT_TRANSPORT,
    }


@pytest.mark.parametrize("firmware", ["IC: 1.064", "not a firmware version"])
async def test_user_flow_without_matching_firmware_is_unchanged(
    hass: HomeAssistant, mock_controller: MagicMock, firmware: str
) -> None:
    """Safe and unparsable firmware versions do not add a setup step."""
    type(mock_controller.system_info).sw_version = property(lambda self: firmware)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"setup_method": "manual"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.100"}
    )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test Pool System"


async def test_user_flow_cannot_connect(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test user flow when connection fails."""
    mock_controller.start.side_effect = ConnectionRefusedError()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    # Select manual entry
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"setup_method": "manual"},
    )

    # Enter IP address
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_unexpected_exception(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test user flow when unexpected exception occurs."""
    mock_controller.start.side_effect = Exception("Unexpected error")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    # Select manual entry
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"setup_method": "manual"},
    )

    # Enter IP address
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": "unknown"}


async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test user flow when device is already configured."""
    # Create an existing entry with the same unique_id
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100"},
        unique_id="test-unique-id-123",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    # Select manual entry
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"setup_method": "manual"},
    )

    # Enter IP address
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow_invalid_host(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test user flow with invalid host."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    # Select manual entry
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"setup_method": "manual"},
    )

    # Enter invalid IP (empty string)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: ""},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": "invalid_host"}


async def test_zeroconf_flow_success(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test successful zeroconf discovery flow."""
    discovery_info = MagicMock()
    discovery_info.host = "192.168.1.100"
    discovery_info.hostname = "pentair-intellicenter.local."
    discovery_info.name = "pentair-intellicenter"
    discovery_info.type = "_http._tcp.local."

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery_info,
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert result["description_placeholders"] == {
        "host": "192.168.1.100",
        "name": "Test Pool System",
    }

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {},
    )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test Pool System"
    assert result["data"] == {CONF_HOST: "192.168.1.100"}


async def test_zeroconf_flow_warns_about_known_issue_firmware(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Zeroconf setup warns about known-issue firmware before creating."""
    type(mock_controller.system_info).sw_version = property(lambda self: "IC: 2.006")
    discovery_info = MagicMock()
    discovery_info.host = "192.168.1.100"
    discovery_info.hostname = "pentair-intellicenter.local."

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery_info,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "firmware_warning"
    assert result["description_placeholders"]["firmware"] == "IC: 2.006"
    assert "http" in result["description_placeholders"]["sources"]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test Pool System"
    assert result["data"] == {CONF_HOST: "192.168.1.100"}


async def test_zeroconf_flow_already_configured_host(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test zeroconf flow when host is already configured."""
    # Create an existing entry with the same host
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100"},
        unique_id="different-unique-id",
    )
    entry.add_to_hass(hass)

    discovery_info = MagicMock()
    discovery_info.host = "192.168.1.100"
    discovery_info.hostname = "pentair-intellicenter.local."

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery_info,
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_zeroconf_flow_cannot_connect(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test zeroconf flow when connection fails."""
    mock_controller.start.side_effect = ConnectionRefusedError()

    discovery_info = MagicMock()
    discovery_info.host = "192.168.1.100"
    discovery_info.hostname = "pentair-intellicenter.local."

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery_info,
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_zeroconf_flow_updates_existing_entry(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test zeroconf flow updates existing entry with new IP."""
    # Create an existing entry with the same unique ID but different host
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.99"},
        unique_id="test-unique-id-123",
    )
    entry.add_to_hass(hass)

    discovery_info = MagicMock()
    discovery_info.host = "192.168.1.100"
    discovery_info.hostname = "pentair-intellicenter.local."

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery_info,
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# -------------------------------------------------------------------------------------
# Options flow tests
# -------------------------------------------------------------------------------------


async def test_options_flow_init_and_save(hass: HomeAssistant) -> None:
    """Test the options flow shows its form and saves new settings.

    Regression test for issue #40: clicking the gear icon raised
    "Config flow could not be loaded: 500 Internal Server Error". The cause was
    ``OptionsFlowHandler.__init__`` assigning ``self.config_entry``; Home
    Assistant made that a read-only property and removed the deprecated setter
    in 2025.12, so the assignment raised ``AttributeError: property
    'config_entry' ... has no setter`` whenever the options flow was created.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Test Pool System",
        data={CONF_HOST: "192.168.1.100", CONF_TRANSPORT: DEFAULT_TRANSPORT},
        options={},
    )
    entry.add_to_hass(hass)

    # Opening the options flow is exactly what clicking the gear icon triggers.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "init"

    schema = result["data_schema"]
    assert schema({})[CONF_TELEMETRY_ENABLED] is True
    assert schema({})[CONF_TELEMETRY_INTERVAL] == 60
    assert schema({})[CONF_ROUND_PUMP_POWER] is True
    # Evidence capture is opt-in: off unless the user enables it.
    assert schema({})[CONF_EVIDENCE_CAPTURE] is False
    for interval in (30, 900):
        assert (
            schema({CONF_TELEMETRY_INTERVAL: interval})[CONF_TELEMETRY_INTERVAL]
            == interval
        )
    for interval in (0, 29, 901):
        with pytest.raises(vol.Invalid):
            schema({CONF_TELEMETRY_INTERVAL: interval})

    # Saving changed options reloads the entry; no panel is needed for that here.
    with patch(
        "custom_components.intellicenter.async_setup_entry", return_value=True
    ) as setup_entry:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_KEEPALIVE_INTERVAL: 120,
                CONF_RECONNECT_DELAY: 45,
                CONF_TELEMETRY_ENABLED: False,
                CONF_TELEMETRY_INTERVAL: 300,
            },
        )
        await hass.async_block_till_done()
    setup_entry.assert_awaited_once()
    # The mocked setup left nothing for the real unload to stop.
    with patch("custom_components.intellicenter.async_unload_entry", return_value=True):
        assert await hass.config_entries.async_unload(entry.entry_id)

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_KEEPALIVE_INTERVAL: 120,
        CONF_RECONNECT_DELAY: 45,
        CONF_TELEMETRY_ENABLED: False,
        CONF_TELEMETRY_INTERVAL: 300,
        CONF_ROUND_PUMP_POWER: True,
        CONF_EVIDENCE_CAPTURE: False,
    }
    assert entry.options == {
        CONF_KEEPALIVE_INTERVAL: 120,
        CONF_RECONNECT_DELAY: 45,
        CONF_TELEMETRY_ENABLED: False,
        CONF_TELEMETRY_INTERVAL: 300,
        CONF_ROUND_PUMP_POWER: True,
        CONF_EVIDENCE_CAPTURE: False,
    }


async def test_options_flow_defaults_from_existing_options(
    hass: HomeAssistant,
) -> None:
    """Test the options form pre-fills defaults from the entry's saved options.

    This exercises the ``self.config_entry`` property resolution: the form's
    defaults are read from ``config_entry.options``, so wrong resolution would
    surface as wrong defaults.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Test Pool System",
        data={CONF_HOST: "192.168.1.100", CONF_TRANSPORT: DEFAULT_TRANSPORT},
        options={
            CONF_KEEPALIVE_INTERVAL: 150,
            CONF_RECONNECT_DELAY: 60,
            CONF_TELEMETRY_ENABLED: False,
            CONF_TELEMETRY_INTERVAL: 90,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "init"

    # The voluptuous schema's Optional markers carry the current values as
    # their defaults.
    defaults = {
        marker.schema: marker.default() for marker in result["data_schema"].schema
    }
    assert defaults[CONF_KEEPALIVE_INTERVAL] == 150
    assert defaults[CONF_RECONNECT_DELAY] == 60
    assert defaults[CONF_TELEMETRY_ENABLED] is False
    assert defaults[CONF_TELEMETRY_INTERVAL] == 90


# -------------------------------------------------------------------------------------
# Reconfigure flow tests
# -------------------------------------------------------------------------------------


async def test_reconfigure_flow_success(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test successful reconfigure flow."""
    # Create an existing entry
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.99"},
        unique_id="test-unique-id-123",
        title="Old Pool System",
    )
    entry.add_to_hass(hass)

    # Start reconfigure flow
    result = await entry.start_reconfigure_flow(hass)

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    # Enter new IP address
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"

    # Verify entry was updated
    assert entry.data[CONF_HOST] == "192.168.1.100"
    assert entry.title == "Test Pool System"


async def test_reconfigure_flow_same_host(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test reconfigure flow with same host (no change)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100"},
        unique_id="test-unique-id-123",
        title="Test Pool System",
    )
    entry.add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_flow_cannot_connect(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test reconfigure flow when connection fails."""
    mock_controller.start.side_effect = ConnectionRefusedError()

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.99"},
        unique_id="test-unique-id-123",
    )
    entry.add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_reconfigure_flow_host_already_configured(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Test reconfigure flow when new host is already configured by another entry."""
    # Create two entries. entry1 carries the unique_id the mocked panel
    # reports so the reconfigure identity guard passes and the flow reaches
    # the host-conflict check.
    entry1 = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.99"},
        unique_id="test-unique-id-123",
    )
    entry1.add_to_hass(hass)

    entry2 = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100"},
        unique_id="unique-id-2",
    )
    entry2.add_to_hass(hass)

    # Try to reconfigure entry1 to use entry2's host
    result = await entry1.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.100"},
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# -------------------------------------------------------------------------------------
# Discover step (library-based discovery) and exception-mapping regressions
# -------------------------------------------------------------------------------------


def _patch_discovery(units):
    """Patch the discovery helpers used by the discover step."""
    from unittest.mock import AsyncMock, patch as mock_patch

    return (
        mock_patch(
            "custom_components.intellicenter.config_flow.discover_intellicenter_units",
            AsyncMock(return_value=units),
        ),
        mock_patch(
            "custom_components.intellicenter.config_flow.zeroconf.async_get_instance",
            AsyncMock(return_value=MagicMock()),
        ),
    )


async def test_discover_flow_success(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Selecting a discovered unit creates an entry."""
    from pyintellicenter import ICUnit

    unit = ICUnit(name="IntelliCenter", host="192.168.1.50", port=6681, ws_port=6680)
    discovery_patch, zc_patch = _patch_discovery([unit])

    with discovery_patch, zc_patch:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"setup_method": "discover"}
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "discover"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device": "192.168.1.50"}
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == "192.168.1.50"


async def test_discover_flow_selected_unit_cannot_connect(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Regression: a failing discovered unit re-shows the form, not a crash.

    The unit-selection call used to sit outside the step's try/except while the
    helper deliberately re-raised CannotConnect, so the flow died with a
    generic 'unknown error' dialog instead of showing cannot_connect.
    """
    from pyintellicenter import ICUnit

    unit = ICUnit(name="IntelliCenter", host="192.168.1.50", port=6681, ws_port=6680)
    discovery_patch, zc_patch = _patch_discovery([unit])
    mock_controller.start.side_effect = ConnectionRefusedError()

    with discovery_patch, zc_patch:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"setup_method": "discover"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device": "192.168.1.50"}
        )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "discover"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_ic_timeout_maps_to_cannot_connect(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Regression: ICTimeoutError is a connection problem, not 'unknown'.

    ICTimeoutError subclasses ICError, NOT the builtin TimeoutError, so the
    old except tuple missed it and a slow-to-answer panel showed 'unknown'.
    """
    from pyintellicenter import ICTimeoutError

    mock_controller.start.side_effect = ICTimeoutError("GetParamList timed out")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"setup_method": "manual"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.168.1.100"}
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_reconfigure_flow_rejects_different_panel(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Regression: reconfigure must not silently rebind to different hardware.

    Without confirmation, pointing the entry at a panel with a different
    identity shows an explicit confirmation form without mutating the entry;
    declining aborts with ``unique_id_mismatch``.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.99"},
        unique_id="the-original-panel",
    )
    entry.add_to_hass(hass)

    # The mocked controller reports a DIFFERENT panel identity
    # ("test-unique-id-123") for the new host.
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.42"},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure_confirm_identity"
    # The entry was not rebound before explicit confirmation.
    assert entry.data[CONF_HOST] == "192.168.1.99"
    assert entry.unique_id == "the-original-panel"

    # Submitting without confirming aborts cleanly with unique_id_mismatch.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"confirm_identity_migration": False},
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "unique_id_mismatch"
    assert entry.data[CONF_HOST] == "192.168.1.99"
    assert entry.unique_id == "the-original-panel"


async def test_reconfigure_flow_confirmed_identity_migration_preserves_entry_id(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """#244: explicit confirmation migrates unique_id and host in place."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Old Pool Name",
        data={CONF_HOST: "192.168.1.99", CONF_TRANSPORT: TRANSPORT_TCP},
        unique_id="the-original-panel",
    )
    entry.add_to_hass(hass)
    original_entry_id = entry.entry_id

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.42", CONF_TRANSPORT: TRANSPORT_WEBSOCKET},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure_confirm_identity"
    assert result["description_placeholders"] == {
        "name": "Old Pool Name",
        "old_unique_id": "the-original-panel",
        "new_name": "Test Pool System",
        "new_unique_id": "test-unique-id-123",
        "host": "192.168.1.42",
    }

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"confirm_identity_migration": True},
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.entry_id == original_entry_id
    assert entry.unique_id == "test-unique-id-123"
    assert entry.data == {
        CONF_HOST: "192.168.1.42",
        CONF_TRANSPORT: TRANSPORT_WEBSOCKET,
    }
    assert entry.title == "Test Pool System"


async def test_reconfigure_flow_identity_migration_rejects_existing_unique_id(
    hass: HomeAssistant, mock_controller: MagicMock
) -> None:
    """Identity migration must abort if another entry already owns the new unique_id."""
    entry1 = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.99"},
        unique_id="the-original-panel",
    )
    entry2 = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100"},
        unique_id="test-unique-id-123",
    )
    entry1.add_to_hass(hass)
    entry2.add_to_hass(hass)

    result = await entry1.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.168.1.42"},
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry1.unique_id == "the-original-panel"
    assert entry1.data[CONF_HOST] == "192.168.1.99"


# -------------------------------------------------------------------------------------
# Reload tests: a change reconnects to the panel at most once (issue #214)
# -------------------------------------------------------------------------------------

OLD_HOST = "192.0.2.1"
NEW_HOST = "192.0.2.2"


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant,
) -> AsyncGenerator[tuple[MockConfigEntry, list[str]]]:
    """Load a real entry over a synthetic transport and record connected hosts."""
    hosts: list[str] = []

    class RecordingConnection(FakeConnection):
        def __init__(self, host: str, *args: object, **kwargs: object) -> None:
            super().__init__(host, *args, **kwargs)
            self.host = host

        async def connect(self) -> None:
            hosts.append(self.host)
            await super().connect()

    panel = ICSystemInfo(
        "SYS",
        {"SNAME": "System", "PROPNAME": "", "VER": "1.064", "MODE": "ENGLISH"},
    )
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: OLD_HOST}, unique_id=panel.unique_id
    )
    entry.add_to_hass(hass)
    with (
        patch("pyintellicenter.controller.ICConnection", RecordingConnection),
        # Patched rather than read from the log: Home Assistant logs each usage
        # report only once per process, so another test could hide it.
        patch("homeassistant.config_entries.report_usage") as report_usage,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hosts == [OLD_HOST]
        yield entry, hosts
        report_usage.assert_not_called()
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_reconfigure_new_host_reloads_once(
    hass: HomeAssistant, loaded_entry: tuple[MockConfigEntry, list[str]]
) -> None:
    """Reconfiguring a loaded entry reconnects exactly once."""
    entry, hosts = loaded_entry

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: NEW_HOST}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()

    assert entry.state is config_entries.ConfigEntryState.LOADED
    # The flow's own check of the new host, then one connection for the reload.
    assert hosts == [OLD_HOST, NEW_HOST, NEW_HOST]


async def test_zeroconf_new_host_reloads_once(
    hass: HomeAssistant, loaded_entry: tuple[MockConfigEntry, list[str]]
) -> None:
    """Rediscovering a loaded panel at a new address reconnects exactly once.

    Home Assistant updates the entry twice here, for the address and for the new
    discovery key, so an update listener that reloads would reconnect twice.
    """
    entry, hosts = loaded_entry

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_ZEROCONF,
            # Home Assistant's zeroconf component always sends a discovery key.
            "discovery_key": DiscoveryKey(
                domain="zeroconf", key=("_http._tcp.local.", "panel"), version=1
            ),
        },
        data=MagicMock(host=NEW_HOST),
    )
    assert result["reason"] == "already_configured"
    await hass.async_block_till_done()

    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert entry.data[CONF_HOST] == NEW_HOST
    # The flow's own check of the new host, then one connection for the reload.
    assert hosts == [OLD_HOST, NEW_HOST, NEW_HOST]


async def test_rename_does_not_reconnect(
    hass: HomeAssistant, loaded_entry: tuple[MockConfigEntry, list[str]]
) -> None:
    """Renaming the entry leaves the panel connection alone."""
    entry, hosts = loaded_entry

    assert hass.config_entries.async_update_entry(entry, title="Renamed pool")
    await hass.async_block_till_done()

    assert hosts == [OLD_HOST]


async def test_options_saved_during_setup_retry_are_used_at_once(
    hass: HomeAssistant,
) -> None:
    """Changed options start a new attempt instead of waiting for the retry."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: OLD_HOST})
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.intellicenter.async_setup_entry",
            side_effect=[ConfigEntryNotReady, True],
        ) as setup_entry,
        patch("custom_components.intellicenter.async_unload_entry", return_value=True),
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        assert entry.state is config_entries.ConfigEntryState.SETUP_RETRY

        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_RECONNECT_DELAY: 45}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

        assert entry.state is config_entries.ConfigEntryState.LOADED
        assert setup_entry.await_count == 2
        assert await hass.config_entries.async_unload(entry.entry_id)
