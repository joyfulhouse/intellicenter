"""Test the Pentair IntelliCenter diagnostics."""

from unittest.mock import MagicMock, PropertyMock, patch

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from pyintellicenter import (
    BODY_TYPE,
    CIRCUIT_TYPE,
    PoolModel,
)
import pytest

from custom_components.intellicenter.coordinator import (
    DEFAULT_ATTRIBUTES_MAP,
    IntelliCenterCoordinator,
)
from custom_components.intellicenter.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.intellicenter.restrictions import RestrictionIndex

pytestmark = pytest.mark.asyncio


@pytest.fixture
def pool_model_for_diagnostics() -> PoolModel:
    """Return a PoolModel for diagnostics testing."""
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    model.add_objects(
        [
            {
                "objnam": "POOL1",
                "params": {
                    "OBJTYP": BODY_TYPE,
                    "SUBTYP": "POOL",
                    "SNAME": "Pool",
                    "STATUS": "ON",
                    "PROPNAME": "My Pool System",
                },
            },
            {
                "objnam": "LIGHT1",
                "params": {
                    "OBJTYP": CIRCUIT_TYPE,
                    "SUBTYP": "INTELLI",
                    "SNAME": "Pool Light",
                    "STATUS": "OFF",
                },
            },
        ]
    )
    return model


def _create_mock_entry(
    hass: HomeAssistant,
    pool_model: PoolModel,
    entry_id: str = "test_entry",
    title: str = "IntelliCenter",
    host: str = "192.168.1.100",
    sw_version: str = "2.0.0",
    uses_metric: bool = False,
    connected: bool = True,
    has_system_info: bool = True,
    has_coordinator: bool = True,
) -> MagicMock:
    """Create a mock config entry with runtime_data."""
    entry = MagicMock()
    entry.entry_id = entry_id
    entry.title = title
    entry.data = {CONF_HOST: host}
    entry.options = {}

    if has_coordinator:
        # Create mock coordinator
        mock_coord = MagicMock(spec=IntelliCenterCoordinator)
        mock_coord.hass = hass
        mock_coord.model = pool_model
        mock_coord.restrictions = RestrictionIndex(pool_model)
        mock_coord.connected = connected

        # Create mock controller
        mock_controller = MagicMock()
        mock_controller.metrics = None  # No metrics by default
        mock_coord.controller = mock_controller

        # Create mock system info
        if has_system_info:
            mock_coord.system_info = MagicMock()
            mock_coord.system_info.sw_version = sw_version
            mock_coord.system_info.uses_metric = uses_metric
        else:
            mock_coord.system_info = None

        entry.runtime_data = mock_coord
    else:
        entry.runtime_data = None

    return entry


async def test_diagnostics_returns_data(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics returns expected data structure."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert "entry" in result
    assert "system_info" in result
    assert "connection_state" in result
    assert "object_count" in result
    assert "objects" in result
    assert "restriction_contexts" in result
    assert "error" not in result


async def test_diagnostics_redacts_sensitive_data(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics redacts sensitive information."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)

    result = await async_get_config_entry_diagnostics(hass, entry)

    # Check that host is redacted
    assert result["entry"]["data"][CONF_HOST] == "**REDACTED**"

    # Check that PROPNAME in pool objects is redacted
    pool_obj = next(o for o in result["objects"] if o["objnam"] == "POOL1")
    assert pool_obj["properties"].get("PROPNAME") == "**REDACTED**"


async def test_diagnostics_object_count(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics returns correct object count."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["object_count"] == 2
    assert len(result["objects"]) == 2


async def test_diagnostics_system_info(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics returns system info."""
    entry = _create_mock_entry(
        hass, pool_model_for_diagnostics, sw_version="2.0.0", uses_metric=True
    )

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["system_info"]["sw_version"] == "2.0.0"
    assert result["system_info"]["uses_metric"] is True


async def test_diagnostics_no_coordinator(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics when coordinator is not found."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics, has_coordinator=False)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert "error" in result
    assert "Coordinator not found" in result["error"]


async def test_diagnostics_no_system_info(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics when system info is None."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics, has_system_info=False)

    result = await async_get_config_entry_diagnostics(hass, entry)

    # Should still work, just with empty system_info
    assert result["system_info"] == {}
    assert result["object_count"] == 2


async def test_diagnostics_object_details(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics includes correct object details."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)

    result = await async_get_config_entry_diagnostics(hass, entry)

    # Find the light object
    light_obj = next(o for o in result["objects"] if o["objnam"] == "LIGHT1")
    assert light_obj["objtype"] == CIRCUIT_TYPE
    assert light_obj["subtype"] == "INTELLI"


async def test_diagnostics_entry_info(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics includes entry info."""
    entry = _create_mock_entry(
        hass,
        pool_model_for_diagnostics,
        entry_id="test_entry_123",
        title="My IntelliCenter",
        host="10.0.0.50",
    )

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["entry"]["entry_id"] == "test_entry_123"
    # The title is the PROPNAME (often a street address) - must be redacted.
    assert result["entry"]["title"] == "**REDACTED**"
    # Host should be redacted
    assert result["entry"]["data"][CONF_HOST] == "**REDACTED**"


async def test_diagnostics_connection_state(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics includes connection state."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics, connected=True)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["connection_state"]["connected"] is True


async def test_diagnostics_connection_state_disconnected(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """Test diagnostics shows disconnected state."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics, connected=False)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["connection_state"]["connected"] is False


@pytest.mark.parametrize("key", ["PASSWRD", "passwrd", "Password", "PASSCODE"])
@pytest.mark.parametrize("has_coordinator", [True, False])
async def test_diagnostics_redacts_permission_credentials(
    hass: HomeAssistant,
    key: str,
    has_coordinator: bool,
) -> None:
    """Raw model and entry data must not bypass credential redaction."""
    secret = "synthetic-access-secret"
    nested = {"records": [{key: secret, "ENABLE": "ON"}]}
    pool_model_for_diagnostics = PoolModel({"PERMIT": {"OBJTYP", key, "nested"}})
    pool_model_for_diagnostics.add_object(
        "PERMIT1", {"OBJTYP": "PERMIT", key: secret, "nested": nested}
    )
    entry = _create_mock_entry(
        hass, pool_model_for_diagnostics, has_coordinator=has_coordinator
    )
    entry.data["nested"] = nested
    entry.options[key] = secret

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert secret not in str(result)
    assert result["entry"]["data"]["nested"]["records"][0][key] == "**REDACTED**"
    assert entry.data["nested"]["records"][0][key] == secret
    permit = pool_model_for_diagnostics["PERMIT1"]
    assert permit is not None
    assert permit.properties[key] == secret
    if has_coordinator:
        obj = next(o for o in result["objects"] if o["objnam"] == "PERMIT1")
        assert obj["properties"][key] == "**REDACTED**"
        assert obj["properties"]["nested"]["records"][0]["ENABLE"] == "ON"


@pytest.mark.parametrize("value", [None, "", "synthetic-access-secret"])
async def test_diagnostics_masks_nested_empty_credentials(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
    value: str | None,
) -> None:
    """Empty credentials are masked too, including within tuple containers."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)
    entry.options["records"] = ({"PassCode": value},)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["entry"]["options"]["records"] == [{"PassCode": "**REDACTED**"}]
    assert entry.options["records"] == ({"PassCode": value},)


async def test_diagnostics_omits_sensitive_exception_text(
    hass: HomeAssistant,
    pool_model_for_diagnostics: PoolModel,
) -> None:
    """An unstructured failure message cannot be safely scrubbed by key."""
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)
    with patch.object(
        type(entry.runtime_data),
        "system_info",
        new_callable=PropertyMock,
        side_effect=ValueError("synthetic-access-secret"),
        create=True,
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["error"] == "Error collecting diagnostics"
    assert "synthetic-access-secret" not in str(result)


PERSONAL_VALUES = {
    "ADDRESS": "1 Synthetic Street",
    "CITY": "Synthetic City",
    "ZIP": "00000-SYN",
    "COUNTRY": "Synthetic Country",
    "EMAIL": "first@synthetic.invalid",
    "EMAIL2": "second@synthetic.invalid",
    "PHONE": "synthetic-phone-1",
    "PHONE2": "synthetic-phone-2",
    "LOCX": "-111.222333",
    "LOCY": "44.555666",
}
SYSTEM_PERSONAL_VALUES = {"NAME": "Synthetic Owner", "STATE": "Synthetic State"}


@pytest.mark.parametrize("objtype", ["SYSTEM", "SYSTIM"])
async def test_diagnostics_redacts_unrequested_personal_fields(
    hass: HomeAssistant, objtype: str
) -> None:
    """The model keeps any field a panel sends, so each must be redacted."""
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    model.add_object("SYS1", {"OBJTYP": objtype, "SNAME": "System", "VER": "1.064"})
    private = PERSONAL_VALUES | SYSTEM_PERSONAL_VALUES
    # None of these are requested; deliver them as an unsolicited push.
    model.process_updates([{"objnam": "SYS1", "params": dict(private)}])
    entry = _create_mock_entry(hass, model)

    result = await async_get_config_entry_diagnostics(hass, entry)

    (obj,) = result["objects"]
    assert {key: obj["properties"][key] for key in private} == dict.fromkeys(
        private, "**REDACTED**"
    )
    assert not [value for value in private.values() if value in str(result)]
    assert obj["properties"]["VER"] == "1.064"
    # Only the download is redacted, not the live model.
    system = model["SYS1"]
    assert system is not None
    assert system["EMAIL"] == PERSONAL_VALUES["EMAIL"]


@pytest.mark.parametrize("change_case", [str.upper, str.lower, str.title])
async def test_diagnostics_redacts_nested_personal_fields(
    hass: HomeAssistant, pool_model_for_diagnostics: PoolModel, change_case
) -> None:
    """Personal fields are redacted at any depth, in any key casing."""
    contact = {change_case(key): value for key, value in PERSONAL_VALUES.items()}
    owner = {change_case(key): value for key, value in SYSTEM_PERSONAL_VALUES.items()}
    pool_model_for_diagnostics.process_updates(
        [
            {
                "objnam": "POOL1",
                "params": {
                    "nested": [
                        ({"deep": contact},),
                        {"objnam": "X", "params": {"OBJTYP": "SYSTEM", **owner}},
                    ]
                },
            }
        ]
    )
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)

    result = await async_get_config_entry_diagnostics(hass, entry)

    private = [*PERSONAL_VALUES.values(), *SYSTEM_PERSONAL_VALUES.values()]
    assert not [value for value in private if value in str(result)]


@pytest.mark.parametrize(
    "marker",
    [
        {"ObjTyp": "SYSTEM"},
        {"OBJTYP": "system"},
        {"ObjType": "Systim"},
        {"OBJTYP": "SYSTEM", "objtype": None},
        {"OBJTYP": "SYSTEM", "objtype": "PUMP"},
        {"OBJTYP": None},
        {"OBJTYP": 4},
        {"OBJTYP": ""},
        {"OBJTYP": "UNKNOWN"},
        {"OBJTYP": "PUMP"},
        {},
    ],
)
async def test_diagnostics_redacts_owner_whatever_the_nested_type(
    hass: HomeAssistant, pool_model_for_diagnostics: PoolModel, marker: dict
) -> None:
    """An unusual or unusable type must not expose the owner's name or state."""
    params = {**marker, **SYSTEM_PERSONAL_VALUES}
    pool_model_for_diagnostics.process_updates(
        [{"objnam": "POOL1", "params": {"nested": [{"params": params}]}}]
    )
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)

    result = await async_get_config_entry_diagnostics(hass, entry)

    private = SYSTEM_PERSONAL_VALUES.values()
    assert not [value for value in private if value in str(result)]
    pool = next(o for o in result["objects"] if o["objnam"] == "POOL1")
    assert pool["properties"]["SNAME"] == "Pool"


@pytest.mark.parametrize("objtype", ["SYSTEM", "SYSTIM"])
@pytest.mark.parametrize(
    "later",
    [
        {"objtype": "system"},
        {"objtype": "PUMP"},
        {"nested": {"OBJTYP": "PUMP", **SYSTEM_PERSONAL_VALUES}},
        {"OBJTYP": None},
        {"OBJTYP": 42},
        {"OBJTYP": "systim"},
        # The library replaces the object's type and keeps its other fields.
        {"OBJTYP": "PUMP"},
        {"OBJTYP": "pump"},
        {"OBJTYP": "SCHED"},
        {"OBJTYP": "CIRCUIT"},
        {"OBJTYP": "BODY"},
    ],
)
async def test_diagnostics_later_reports_cannot_expose_owner(
    hass: HomeAssistant, objtype: str, later: dict
) -> None:
    """A later report cannot turn redaction off for a system or clock object."""
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    model.add_object("SYS1", {"OBJTYP": objtype, "SNAME": "System"})
    model.process_updates([{"objnam": "SYS1", "params": dict(SYSTEM_PERSONAL_VALUES)}])
    model.process_updates([{"objnam": "SYS1", "params": later}])
    entry = _create_mock_entry(hass, model)

    result = await async_get_config_entry_diagnostics(hass, entry)

    private = SYSTEM_PERSONAL_VALUES.values()
    assert not [value for value in private if value in str(result)]


@pytest.mark.parametrize("objtype", ["SYSTEM", "SYSTIM", "CIRCUIT", "SENSE"])
@pytest.mark.parametrize("field", ["SUBTYP", "VER", "restriction_contexts"])
@pytest.mark.parametrize("wrap", [dict, lambda value: [value]])
async def test_diagnostics_redacts_data_nested_in_other_panel_fields(
    hass: HomeAssistant, objtype: str, field: str, wrap
) -> None:
    """The library accepts nested data in fields that are exported separately."""
    private = PERSONAL_VALUES | SYSTEM_PERSONAL_VALUES
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    model.add_object("X1", {"OBJTYP": objtype, "SNAME": "Kept"})
    model.process_updates([{"objnam": "X1", "params": {field: wrap(private)}}])
    entry = _create_mock_entry(hass, model)
    system_info = MagicMock(sw_version=wrap(private), uses_metric=False)
    with patch.object(
        type(entry.runtime_data),
        "system_info",
        new_callable=PropertyMock,
        return_value=system_info,
        create=True,
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)

    assert "error" not in result
    assert not [value for value in private.values() if value in str(result)]
    expected = "**REDACTED**" if objtype == "SYSTEM" else "Kept"
    assert result["objects"][0]["properties"]["SNAME"] == expected


async def test_diagnostics_redacts_installation_identifier(
    hass: HomeAssistant, pool_model_for_diagnostics: PoolModel
) -> None:
    """The system object's SNAME identifies the installation; others are names."""
    identifier = "synthetic-installation-id"
    pool_model_for_diagnostics.add_object(
        "_5451", {"OBJTYP": "SYSTEM", "SNAME": identifier, "VER": "1.064"}
    )
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert identifier not in str(result)
    objects = {obj["objnam"]: obj["properties"] for obj in result["objects"]}
    assert objects["_5451"]["SNAME"] == "**REDACTED**"
    assert objects["_5451"]["VER"] == "1.064"
    assert objects["POOL1"]["SNAME"] == "Pool"
    # Only the download is redacted, not the live model.
    system = pool_model_for_diagnostics["_5451"]
    assert system is not None
    assert system["SNAME"] == identifier


@pytest.mark.parametrize("key", ["attribute", "Attribute"])
async def test_diagnostics_redacts_personal_fields_in_evidence_records(
    hass: HomeAssistant, pool_model_for_diagnostics: PoolModel, key: str
) -> None:
    """Timeline records name the field in a value, not in a key."""
    private = PERSONAL_VALUES | SYSTEM_PERSONAL_VALUES

    def change(objtype: str, attribute: str, value: str) -> dict:
        return {
            "objnam": "X",
            "objtype": objtype,
            key: attribute,
            "before": value,
            "after": value,
        }

    evidence = {
        "snapshot": {
            "any": {
                "SYS1": {
                    "objtype": "SYSTEM",
                    "fields": {
                        name: {"value": value, "receipt": None}
                        for name, value in private.items()
                    },
                }
            }
        },
        "timeline": {
            "changes": {
                "any": [
                    *(change("SYSTEM", name, value) for name, value in private.items()),
                    change("CIRCUIT", "STATUS", "ON"),
                ]
            }
        },
    }
    entry = _create_mock_entry(hass, pool_model_for_diagnostics)
    with patch(
        "custom_components.intellicenter.diagnostics._evidence_capture",
        return_value=evidence,
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)

    assert not [value for value in private.values() if value in str(result)]
    changes = result["evidence_capture"]["timeline"]["changes"]["any"]
    assert [change[key] for change in changes] == [*private, "STATUS"]
    assert {change["after"] for change in changes[:-1]} == {"**REDACTED**"}
    assert (changes[-1]["before"], changes[-1]["after"]) == ("ON", "ON")


async def test_diagnostics_keeps_equipment_names_and_restriction_state(
    hass: HomeAssistant,
) -> None:
    """Friendly names stay, and so does this integration's own ``state`` output."""
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    names = {"P1": "Main Pump", "SCH1": "Morning", "C1": "Spa Jets"}
    types = {"P1": "PUMP", "SCH1": "SCHED", "C1": "CIRCUIT"}
    model.add_objects(
        [
            {"objnam": objnam, "params": {"OBJTYP": types[objnam], "SNAME": name}}
            for objnam, name in names.items()
        ]
    )
    model.process_updates(
        [{"objnam": "P1", "params": {"NAME": "P1", "RPM": "2400", "EMAIL": ""}}]
    )
    entry = _create_mock_entry(hass, model)

    result = await async_get_config_entry_diagnostics(hass, entry)

    objects = {o["objnam"]: o["properties"] for o in result["objects"]}
    assert {objnam: fields["SNAME"] for objnam, fields in objects.items()} == names
    # NAME is masked on every type. An empty value shows the field is unset.
    assert objects["P1"]["NAME"] == "**REDACTED**"
    assert (objects["P1"]["RPM"], objects["P1"]["EMAIL"]) == ("2400", "")
    assert set(result["restriction_contexts"]) == {"P1", "C1"}
    for context in result["restriction_contexts"].values():
        assert context["state"] in {"active", "unknown", "clear"}
