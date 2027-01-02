"""Constants for the Pentair IntelliCenter integration."""

from __future__ import annotations

from typing import Literal

# UnitOfRatio only exists on Home Assistant >= 2026.7, while the legacy
# CONCENTRATION_PARTS_PER_MILLION constant is deprecated there (removal in
# 2027.8) but is all that older supported cores provide.
try:
    from homeassistant.const import UnitOfRatio

    CONCENTRATION_PPM = UnitOfRatio.PARTS_PER_MILLION
except ImportError:  # Home Assistant < 2026.7
    from homeassistant.const import CONCENTRATION_PARTS_PER_MILLION

    CONCENTRATION_PPM = CONCENTRATION_PARTS_PER_MILLION

# Integration domain
DOMAIN = "intellicenter"

# Fired on the HA bus each time the panel connection is re-established after an
# outage. IntelliCenter firmware 1.064 cannot report whether the panel itself
# restarted, so consumers holding state the panel cannot re-measure (e.g.
# GloBrite colour position) should treat every event as a possible panel
# restart and threshold on ``outage_seconds`` if short blips should be ignored.
EVENT_RECONNECTED = "intellicenter_reconnected"

# Units of measurement (not available in Home Assistant constants)
CONST_RPM = "rpm"  # revolutions per minute
CONST_GPM = "gpm"  # gallons per minute

CALIB_ATTR = "CALIB"  # not yet in pyintellicenter
DNTSTP_ATTR = "DNTSTP"  # not yet in pyintellicenter
HTSRC_ATTR = "HTSRC"  # not yet exported by pyintellicenter
LIMIT_ATTR = "LIMIT"  # not yet in pyintellicenter
MANHT_ATTR = "MANHT"  # not yet in pyintellicenter
PORT_ATTR = "PORT"  # not yet in pyintellicenter
PRIMFLO_ATTR = "PRIMFLO"  # not yet in pyintellicenter
PRIMTIM_ATTR = "PRIMTIM"  # not yet in pyintellicenter
PROBE_ATTR = "PROBE"  # not yet in pyintellicenter
SINGLE_ATTR = "SINGLE"  # not yet in pyintellicenter

# IntelliCenter CHEM object subtypes
CHLORINATOR_SUBTYPE = "ICHLOR"
CHEM_CONTROLLER_SUBTYPE = "ICHEM"

# Configuration option keys
CONF_KEEPALIVE_INTERVAL = "keepalive_interval"
CONF_RECONNECT_DELAY = "reconnect_delay"
CONF_EVIDENCE_CAPTURE = "evidence_capture"
CONF_TELEMETRY_ENABLED = "telemetry_enabled"
CONF_TELEMETRY_INTERVAL = "telemetry_interval"
CONF_TRANSPORT = "transport"

# Transport type values
TRANSPORT_TCP = "tcp"
TRANSPORT_WEBSOCKET = "websocket"
TransportType = Literal["tcp", "websocket"]

# Default values for configuration options
DEFAULT_KEEPALIVE_INTERVAL = 90  # seconds
DEFAULT_RECONNECT_DELAY = 30  # seconds
DEFAULT_TELEMETRY_INTERVAL = 60
DEFAULT_TRANSPORT = "tcp"  # type: TransportType

# Minimum/maximum values for configuration options
MIN_KEEPALIVE_INTERVAL = 30
MAX_KEEPALIVE_INTERVAL = 300
MIN_RECONNECT_DELAY = 10
MAX_RECONNECT_DELAY = 120
MIN_TELEMETRY_INTERVAL = 30
MAX_TELEMETRY_INTERVAL = 900

# Fault flags (ON/OFF) a pump reports, and the label of their binary sensor.
PUMP_FAULT_ATTRS = {
    "ALARM": "alarm",
    "CURRENT": "current fault",
    "VOLT": "voltage fault",
}
