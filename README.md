# Pentair IntelliCenter for Home Assistant

Control your Pentair IntelliCenter pool system directly from Home Assistant with real-time local updates.

[![GitHub Release][releases-shield]][releases]
[![License][license-shield]](LICENSE)
[![HACS][hacs-shield]][hacs]
[![CI][ci-shield]][ci]
[![Quality Scale][quality-shield]][quality]
[![Project Maintenance][maintenance-shield]][maintenance]
[![GitHub Sponsors][sponsors-shield]][sponsors]
[![Ko-fi][kofi-shield]][kofi]
[![Built with Omnigent][omnigent-shield]][omnigent]

## What Does This Integration Do?

This integration connects your Pentair IntelliCenter pool control system to Home Assistant using a **100% local connection**. No cloud services, no internet dependency - just direct communication with your IntelliCenter over your local network.

- **Monitor Everything**: Pool/spa temperature, pump status, chemistry levels, heater activity
- **Control Your Pool**: Turn on lights, adjust heater setpoints, activate circuits, run light shows
- **Create Automations**: Schedule spa warmups, trigger party lighting, get freeze protection alerts
- **Real-time Updates**: Push-based notifications for instant state changes (no polling)

## Features

- **Local Connection**: Direct communication on port 6681 - no cloud required, no authentication needed
- **Flexible Transport**: Choose between TCP or WebSocket connections based on your network setup
- **Automatic Discovery**: Zeroconf/mDNS discovers your IntelliCenter automatically
- **Real-time Updates**: Push-based notifications for instant state changes
- **Restriction Context**: Read-only [equipment diagnostics](docs/restriction-context.md) separate freeze observations, cover position/enablement, and unknown dependencies from measured equipment state
- **Reliable Connection**: Automatic reconnection with exponential backoff and circuit breaker
- **Highly Responsive**: Optimized async architecture with intelligent request queuing
- **Comprehensive Support**: Pools, spas, lights, pumps, heaters, chemistry, schedules, covers
- **Multi-Language**: User interface available in 12 languages
- **Easy Reconfiguration**: Change connection settings without removing the integration

## What's New in v3.9.0

This release fixes cover semantics, heater detection, and adds firmware awareness — with major contributions from @bhamiltoncx:

- **Correct Pool Cover Behavior** (thanks @bhamiltoncx): the integration previously conflated a cover's *enabled* setting with its *position*. Position now comes from the panel's real position attribute (`POSIT`). On older firmware that doesn't report position (e.g. IC 1.064), the cover state shows unknown and open/close report a clear error — previously these commands silently toggled the cover's enabled setting instead of moving it. (Note: v3.9.0 also hid covers whose `STATUS` read `OFF`, which made some covers go permanently unavailable — corrected in a later release; see issue #107.)
- **Cross-Body Heater Detection** (thanks @bhamiltoncx): a heater actively heating a body that isn't in its configured body list (possible on real panels) is now correctly reported as heating.
- **Firmware Advisories**: the integration now recognizes firmware releases with documented problems (e.g. the withdrawn 2.x line) and raises a dismissible Repairs warning — and warns during initial setup before you finish adding the integration.
- **"Not in Auto" Problem Sensor**: turns on when the panel is left in Service or Time Out mode (e.g. after maintenance or a power outage), which silently suspends schedules and automatic valve/pump control.
- **Fully Localized**: all new warnings and errors are translated into the 12 supported languages.
- **Circulation Watchdog Example**: new README automation example that detects a stuck valve indirectly from the pump's hydraulic signature (valve actuators have no feedback path to IntelliCenter).

## Architecture

This integration is built on two separate packages:

| Package | Description |
|---------|-------------|
| **[pyintellicenter](https://github.com/joyfulhouse/pyintellicenter)** | Standalone Python library for IntelliCenter protocol ([PyPI](https://pypi.org/project/pyintellicenter/)) |
| **intellicenter** | Home Assistant integration (this repository) |

The protocol layer was extracted to `pyintellicenter` v0.1.0+ to enable:
- Independent development and testing of the protocol library
- Reuse in other projects outside Home Assistant
- Cleaner separation of concerns

## Prerequisites

Before installing this integration, you need:

| Requirement | Details |
|-------------|---------|
| **Home Assistant** | Version **2025.11** or newer |
| **IntelliCenter** | i5P, i7P, i9P, or i10P panel |
| **Network** | Local network access to IntelliCenter (TCP port 6681) |

## Installation

See **[INSTALL.md](INSTALL.md)** for the complete guide.

**Quick version (HACS):** add this repository as a custom repository in HACS,
install **Pentair IntelliCenter**, restart Home Assistant, then add the
integration from **Settings → Devices & Services**.

[![Open in HACS][hacs-repo-shield]][hacs-repo]

## Configuration

### Automatic Discovery

Your IntelliCenter should be discovered automatically:

1. Navigate to **Settings** → **Devices & Services**
2. Look for "Pentair IntelliCenter" under **Discovered**
3. Click **Configure** and confirm

### Manual Setup

If discovery doesn't work:

1. Navigate to **Settings** → **Devices & Services**
2. Click **Add Integration** (bottom right)
3. Search for "Pentair IntelliCenter"
4. Enter your IntelliCenter's IP address
5. Select transport type (TCP recommended, WebSocket available as alternative)

**Finding your IP address:**
- Router's DHCP client list (look for "Pentair")
- Pentair mobile app: Settings → System Information
- IntelliCenter display panel

> **Tip:** Assign a static IP or DHCP reservation to prevent address changes.

### Reconfiguration

To change the IP address or transport type after setup:

1. Navigate to **Settings** → **Devices & Services**
2. Find the IntelliCenter integration
3. Click the three dots (⋮) → **Reconfigure**
4. Update the IP address and/or transport type
5. The integration will reconnect with the new settings

### Advanced Options

After setup, configure connection settings:

1. **Settings** → **Devices & Services** → **IntelliCenter** → **Configure**
2. Available options:
   - **Keepalive Interval** (30-300s, default 90): Connection health check frequency
   - **Reconnect Delay** (10-120s, default 30): Initial retry delay after disconnect
   - **Refresh temperature and salt readings** (on by default): Reads back telemetry
     that can go stale even on a healthy connection. Disabling this leaves push
     updates active but may allow readings to freeze.
   - **Refresh interval** (30-900s, default 60): Time between periodic reads while
     enabled. Longer intervals reduce requests but can delay recovery.
   - **Round pump power to 25 W** (on by default): Reduces how often the power
     sensors update. Turn it off to see exact watts and gradual changes.
   - **Record evidence for diagnostics (advanced)** (off by default): Records
     timestamped panel reports in memory for the diagnostics download, so you can
     attach the exact evidence an open issue asks for. It sends no commands. See
     [Evidence capture](docs/evidence-capture.md).

## Supported Equipment

| Category | Entity Type | Features |
|----------|-------------|----------|
| **Pool/Spa** | Switch, Sensors, Water Heater | On/off, temperature, heater control (incl. HCOMBO hybrid modes) |
| **Lights** | Light | On/off, color effects (IntelliBrite, MagicStream) |
| **Light Shows** | Light | Coordinated multi-light effects and the Color Sync action over TCP or WebSocket |
| **Circuits** | Switch | All "Featured" circuits (cleaner, blower, etc.) |
| **Pumps** | Binary Sensor, Sensors | Running status, power (W), speed (RPM), flow (GPM) |
| **Chemistry** | Sensors, Number | pH, ORP, tank levels, setpoints (IntelliChem) |
| **Heat Pumps** | Climate | UltraTemp heating/cooling with presets |
| **Heaters** | Binary Sensor, Water Heater | Running status; HCOMBO (UltraTemp ETi Hybrid) Gas/Heat Pump/Hybrid/Dual modes |
| **Schedules** | Binary Sensor, Switch | Active status and schedule details (disabled by default); the schedule switch (disabled by default) shows the panel-reported enabled state only. Turning it on or off raises an error and sends nothing, because the panel's local API does not yet support enabling or disabling schedules ([#218](https://github.com/joyfulhouse/intellicenter/issues/218)); use the Pentair app |
| **System** | Switch, Binary Sensor, Sensors | Vacation mode, freeze protection, temperatures, System Mode (`auto`/`service`/`timeout`), "Not in Auto" problem indicator, firmware advisories (a Repairs warning is raised for firmware with documented issues, e.g. the pulled 2.x line) |
| **Covers** | Cover | Pool cover position (`POSIT`) and open/close; availability follows the panel connection (STATUS never hides the entity); older firmware without position reporting shows unknown |

### Advanced System Settings

The **Manual operation priority** configuration switch controls `MANOVR` when
one tracked panel object reports a recognized `ON`/`OFF` value. **Spa Manual
Heat** remains a separate `MANHT` switch with its existing entity identity.
Unknown or ambiguous priority state disables writes; a write acknowledgement
alone does not change the displayed state.

Optional diagnostic sensors show the reported clock source/format/DST setting,
panel time-zone offset, persistent pump-valve/pump-heater delay settings, and
solar-relay settings. Enable them from the entity list when needed. Unsupported
or malformed values remain unknown; a delay setting does not indicate an active
delay. Setup and reconnect perform no configuration writes.

Clock, delay, and solar-relay editing require further validation. See
[advanced settings and evidence gates](docs/advanced-system-settings.md).

Panel alert-preference controls await a validated library contract. Existing
chemistry alert sensors report active faults independently of notification
preferences. See [alert-preference requirements](docs/alert-preferences.md).

### Heater Mode and Activity

The water heater's state is the selected operation (for example, **Gas Heater**
or **Gas Only**). It stays selected when the body stops or reaches temperature.
The separate `heating_status` attribute reports panel activity:

| Activity | Meaning | Entity icon |
|----------|---------|-------------|
| `heating` | Body on, heat source selected, positive `HTMODE` | Flame |
| `idle` | Body on, heat source selected, `HTMODE=0` | Thermometer |
| `off` | Body off or heating disabled | Power |
| `unknown` | Required activity telemetry missing or malformed | Help |
| `cooling` | Positive `HTMODE` and the assigned heater reports `COOL=ON` | Snowflake |

This is body activity reported by IntelliCenter, not independent flame
confirmation or identification of the firing source in a multi-source system.
A target above the current temperature alone does not establish heating: flow
interlocks, delays, and inactive bodies can prevent it. On a lost connection,
the entity becomes unavailable.

To show both mode and activity using a built-in dashboard card, replace the
example entity ID with your pool or spa water heater:

```yaml
type: entities
entities:
  - entity: water_heater.pool
    name: Selected heat source
  - type: attribute
    entity: water_heater.pool
    attribute: heating_status
    name: Heating activity
```

Cards control their own coloring and may use fixed icons. Remove any entity
icon customization or card icon override to use the integration's changing
icon. The water heater's main state continues to show the selected mode; use
the activity attribute for heating/idle text. Automations that previously
tested whether `heating_status` was absent should now test for `off`.

### Body (Pool/Spa) Last Temp Sensor

- **Last Temp** (`sensor`, one per body, e.g. "Pool Last Temp"): the body's last
  recorded water temperature (`LSTTMP`), enabled by default. Unlike the physical
  Water Sensor — whose probe sits in an above-ground pipe and reads colder when
  the pump is off — the Last Temp value latches the last circulating temperature,
  so it stays accurate while the pump is idle.

### Sensor Calibration

Calibration number support is staged behind device-verified limits; no production
firmware is enabled yet. Existing raw probe sensors and calibration attributes
remain available. See [sensor calibration](docs/SENSOR_CALIBRATION.md) for units,
readback handling and the remaining device evidence required for issue #185.

### Connection Status

Each successfully loaded IntelliCenter integration has an enabled diagnostic
**Connection** binary sensor on its existing device. Home Assistant displays
Connected (`on`) when the integration observes a live local transport, and
Disconnected (`off`) when it observes a lost connection. The sensor stays
available during a known disconnection so automations can use `off`.

This measures the detected transport connection, not panel power or complete
equipment/model synchronization. It can report `on` during reconnect backfill
before initialization finishes; if initialization fails, it returns to `off`
before the next retry wait. A network problem can look like a panel outage.
No extra polling or keepalive requests are added, and outage detection is no
faster than the integration's existing connection handling.

For an otherwise quiet connection with default settings, a silent network loss
may take roughly **225-315 seconds** to be detected and published, including
keepalive timeouts and disconnect debounce. This is an estimate, not an SLA or
maximum: request contention, traffic, and connection settings can change the
delay. Short interruptions can be suppressed by the existing debounce.

During Home Assistant startup/restart, or an integration reload that cannot
connect, the registered sensor is **unavailable**, not a fabricated `off`.
A first setup failure creates no new sensor until setup succeeds. Unavailable
means the integration cannot currently provide the observation; it does not
prove the panel is powered off. A last-response timestamp is not provided.

The example below handles sustained `off` and `unavailable` separately. Replace
`binary_sensor.your_pool_connection` with your entity ID. The five-minute hold
starts after the state is published, adding to detection time. Home Assistant
state-trigger `for` timers reset on Home Assistant restart or automation reload;
integration reload can also interrupt a continuous `off` hold by changing the
state to `unavailable`. These timers do not persist across restarts. If you need
an alert deadline that survives restarts, store it separately (for example, in
an `input_datetime`) and check it after startup.

```yaml
automation:
  - alias: "Pool: Connection observation missing"
    triggers:
      - trigger: state
        entity_id: binary_sensor.your_pool_connection
        to: "off"
        for: "00:05:00"
        id: disconnected
      - trigger: state
        entity_id: binary_sensor.your_pool_connection
        to: "unavailable"
        for: "00:05:00"
        id: unavailable
    actions:
      - choose:
          - conditions: "{{ trigger.id == 'disconnected' }}"
            sequence:
              - action: persistent_notification.create
                data:
                  title: "Pool connection lost"
                  message: "IntelliCenter's detected connection has been off for five minutes. Check the panel and network."
          - conditions: "{{ trigger.id == 'unavailable' }}"
            sequence:
              - action: persistent_notification.create
                data:
                  title: "Pool connection status unavailable"
                  message: "The integration has not provided connection status for five minutes. Check Home Assistant setup and the network; this does not prove a panel outage."
```

### Reconnect Event

Each time the integration re-establishes the panel connection after an outage,
it fires an `intellicenter_reconnected` event:

| Field | Meaning |
| --- | --- |
| `config_entry_id` | The IntelliCenter config entry that reconnected |
| `disconnected_at` | UTC ISO timestamp of the first observed disconnect, or `null` if none was observed |
| `reconnected_at` | UTC ISO timestamp of the reconnect |
| `outage_seconds` | Outage length in seconds (one decimal), or `null` |

IntelliCenter does not report whether the panel itself restarted (firmware
`1.064` has no uptime or boot counter), so this event cannot tell a panel power
loss from a network interruption. Treat every event as a *possible* panel
restart, and use `outage_seconds` as a threshold if short blips should be
ignored. A panel restart that happens while Home Assistant is itself restarting
produces no event. The most recent outage also appears under
`connection_state.last_outage` in the integration's diagnostics.

## Automation Examples

### Color Sync for a GloBrite Light Group

Group editing and equipment commissioning remain gated on device evidence;
see [the commissioning requirements](docs/GROUP_COMMISSIONING.md).

Use the `intellicenter.color_sync` action with the complete light-group entity:

```yaml
action:
  - service: intellicenter.color_sync
    target:
      entity_id: light.pool_light_group
```

Color Sync is intentionally limited to the hardware-confirmed safety envelope:
firmware `1.064`, one complete light group containing exactly two distinct
GloBrite members, and a uniform starting state in which the group and both
members are all off or all on. The common state where both members are on but
the group itself is off is rejected, so turn both members off first. Color Set,
Color Swim, and member-position controls are not exposed.

Before 3.13.1, real panels were always refused because their firmware
version text (`IC: 1.064 , ICWEB:...`) was compared verbatim
([pyintellicenter #134](https://github.com/joyfulhouse/pyintellicenter/issues/134)).
The physical colours GloBrite fixtures show after Sync have not been confirmed
on hardware. To repair colours, see
[Recovering GloBrite Colours](#recovering-globrite-colours-after-a-possible-power-loss).

The call is synchronous. On the observed firmware it usually takes roughly
96-97 seconds plus request latency because it waits for the physical action, a
60-second post-terminal observation, and a final controller read before
returning. During that interval, other IntelliCenter object mutations requested
through this Home Assistant connection fail immediately rather than queueing
behind Color Sync. Read-only updates continue. Urgent control from the physical
panel remains available, but changing panel state during the action can make the
action report an incomplete outcome.

An explicit failure means dispatch did not begin or IntelliCenter rejected the
command, so no action was confirmed. An uncertain no-response outcome means
dispatch started but IntelliCenter did not respond, so the action may have run.
An acknowledged or visibly started but incomplete outcome means authoritative
completion could not be confirmed. For either uncertain or incomplete outcomes,
inspect the lights and panel state before retrying.

### Light Colour Is the Last Commanded Effect

A colour light's `effect` (and its raw `USE` attribute) is the effect
IntelliCenter last *commanded*. It is not measured from the fixture.
GloBrite lights give no feedback. Owner-authorized measurements on firmware
`1.064` ([pyintellicenter #132](https://github.com/joyfulhouse/pyintellicenter/issues/132))
found:

| Behaviour | Measured |
| --- | --- |
| Time until `effect` updates | 0.4-1.1 s after the command. This is long before the light changes, so it is **not** a completion signal |
| Physical colour change | About 16 s of power sequencing (dark, old colour, dark, new colour) |
| Power off during that sequence | Before about 15 s, the light keeps its **old** colour while `effect` shows the new one (desync) |
| Plain turn-on | Resumes whatever colour the fixture physically holds. It does not re-sequence |
| Same effect as the current one | Ignored by the panel, so it cannot repair a desync |
| A **different** effect | Re-sequences the fixture to an absolute colour, which repairs a desync |

In practice:

- Wait **at least 30 seconds** after setting an effect before you turn the
  light off or send another effect. "Set the next colour, then switch off a
  second later" leaves the fixture on its old colour.
- After a power interruption to the panel or the lights, the fixture can
  show a different colour while Home Assistant and the Pentair app still
  report the old one. That stays true until a different effect is sent.

### Recovering GloBrite Colours After a Possible Power Loss

The measured repair for one light: switch it on, send a **different** effect,
wait 30 s, send the effect you want back, and wait 30 s. A script for this:

```yaml
script:
  pool_light_resequence:
    alias: "Pool: Re-sequence GloBrite light"
    description: >-
      Re-sequences one GloBrite light to the effect the panel already reports.
      Leaves the light on; the caller switches it off.
    mode: parallel
    max: 4
    fields:
      target_light:
        description: The GloBrite light entity to repair
        example: light.pool_lights
    sequence:
      - action: light.turn_on
        target:
          entity_id: "{{ target_light }}"
      - variables:
          want: "{{ state_attr(target_light, 'effect') }}"
      - if:
          - condition: template
            value_template: >-
              {{ want not in (state_attr(target_light, 'effect_list') or []) }}
        then:
          - stop: The light reports no known effect to re-sequence to
            error: true
      # Any effect other than the current one forces a full power sequence.
      - action: light.turn_on
        target:
          entity_id: "{{ target_light }}"
        data:
          effect: "{{ 'Blue' if want == 'White' else 'White' }}"
      - delay: "00:00:30"
      - action: light.turn_on
        target:
          entity_id: "{{ target_light }}"
        data:
          effect: "{{ want }}"
      - delay: "00:00:30"
```

The automation below is adapted from a production installation. The panel
cannot tell a power loss from a network blip, so it marks the colours
*unverified* on every `intellicenter_reconnected` event. When nothing is in
use, it re-sequences each light and records the outcome. Several things gate
the repair:

- it is daytime;
- the connection has been back for at least 10 minutes;
- both lights and their group have been off for at least 2 minutes;
- the spa heater is off;
- the yard is empty.

Create the helper first, then replace every entity ID with your own:

```yaml
input_select:
  pool_light_color_state:
    name: Pool light colour state
    icon: mdi:palette
    # "unverified" first, so a helper restored without state resyncs once.
    options: [unverified, syncing, verified, failed]

automation:
  - id: pool_light_color_resync
    alias: "Pool: Light colour resync"
    mode: queued
    max: 5
    max_exceeded: silent
    triggers:
      - trigger: event
        event_type: intellicenter_reconnected
        id: reconnect
      - trigger: time_pattern
        minutes: /5
        id: tick
    actions:
      - variables:
          lights: [light.pool_lights, light.spa_light, light.pool_light_group]
          decision: >-
            {%- set cs = states['input_select.pool_light_color_state'] -%}
            {%- set link = states['binary_sensor.your_pool_connection'] -%}
            {%- set ns = namespace(off=true) -%}
            {%- for e in lights -%}
              {%- set s = states[e] -%}
              {%- if s is none or s.state != 'off'
                    or (now() - s.last_changed).total_seconds() < 120 -%}
                {%- set ns.off = false -%}
              {%- endif -%}
            {%- endfor -%}
            {%- if cs is none or link is none -%} hold
            {%- elif trigger.id == 'reconnect' -%}
              {{ 'invalidate' if cs.state != 'unverified' else 'hold' }}
            {%- elif cs.state == 'syncing'
                  and (now() - cs.last_changed).total_seconds() >= 570 -%} abandon
            {%- elif cs.state == 'unverified' and ns.off
                  and is_state('sun.sun', 'above_horizon')
                  and link.state == 'on'
                  and (now() - link.last_changed).total_seconds() >= 600
                  and state_attr('water_heater.spa', 'heating_status') == 'off'
                  and is_state('binary_sensor.backyard_motion', 'off') -%} sync
            {%- else -%} hold
            {%- endif -%}
      - choose:
          - conditions: "{{ decision == 'invalidate' }}"
            sequence:
              - action: input_select.select_option
                target:
                  entity_id: input_select.pool_light_color_state
                data:
                  option: unverified
          # "syncing" before the first command and "verified" only after both
          # lights finish, so an interrupted run never reads as verified.
          - conditions: "{{ decision == 'sync' }}"
            sequence:
              - action: input_select.select_option
                target:
                  entity_id: input_select.pool_light_color_state
                data:
                  option: syncing
              - action: script.pool_light_resequence
                data:
                  target_light: light.pool_lights
              - action: script.pool_light_resequence
                data:
                  target_light: light.spa_light
              - action: input_select.select_option
                target:
                  entity_id: input_select.pool_light_color_state
                data:
                  option: verified
              - action: light.turn_off
                continue_on_error: true
                target:
                  entity_id: [light.pool_lights, light.spa_light]
          # A run that raised or was cut short by a restart stays "syncing".
          # After 10 minutes, switch the lights off and report it. Nothing
          # retries automatically.
          - conditions: "{{ decision == 'abandon' }}"
            sequence:
              - action: input_select.select_option
                target:
                  entity_id: input_select.pool_light_color_state
                data:
                  option: failed
              - action: light.turn_off
                continue_on_error: true
                target:
                  entity_id: [light.pool_lights, light.spa_light]
              - action: notify.notify
                continue_on_error: true
                data:
                  title: Pool light resync failed
                  message: >-
                    The pool and spa lights could not be re-sequenced, so their
                    colours may differ from what the app shows. With both lights
                    off, run script.pool_light_resequence for each light.
```

The production version also skips the spa light while a heating routine
controls it. Add similar guards for anything of your own that drives these
lights.

**Color Sync is not the recovery here.** A successful Sync keeps each light's
reported effect, and re-sending that same effect afterwards is ignored. The
physical result of Sync on these fixtures has not been measured. To be sure
of a light's colour, re-sequence it through a different effect as above.

### Evening Spa Warmup

```yaml
automation:
  - alias: "Evening Spa"
    trigger:
      - platform: sun
        event: sunset
        offset: "-00:30:00"
    action:
      - service: switch.turn_on
        target:
          entity_id: switch.spa
      - service: water_heater.set_temperature
        target:
          entity_id: water_heater.spa
        data:
          temperature: 102
```

### Pool Party Lights

```yaml
automation:
  - alias: "Pool Party Mode"
    trigger:
      - platform: state
        entity_id: input_boolean.party_mode
        to: "on"
    action:
      - service: light.turn_on
        target:
          entity_id: light.pool_light
        data:
          effect: "Party"
```

### Freeze Protection Alert

```yaml
automation:
  - alias: "Freeze Protection Alert"
    trigger:
      - platform: state
        entity_id: binary_sensor.freeze_protection
        to: "on"
    action:
      - service: notify.mobile_app
        data:
          title: "Pool Alert"
          message: "Freeze protection activated!"
```

### Circulation Watchdog (Stuck Valve Detection)

Valve actuators (including the IntelliValve) have no feedback path to
IntelliCenter — the panel drives them blind over a 3-wire 24VAC interface, so
neither IntelliCenter nor this integration can report a valve's position or
mode directly. Notably, IntelliValves can come back up in SERVICE mode after a
power outage and stay there until the MODE button is physically pressed,
silently stopping proper circulation.

Circulation problems can still be detected indirectly through the pump's
hydraulic signature: for a variable-speed pump, power follows the affinity law
(watts ∝ RPM³) with a plumbing-specific constant. A valve stuck in the wrong
position changes the hydraulic curve, pushing power measurably off that line.

To calibrate, note your pump's steady-state watts at each scheduled RPM and
compute `watts / rpm³` (it should be nearly identical across speeds); use that
as the constant below (`5.6e-8` is one real-world example).

```yaml
automation:
  - alias: "Pool Circulation Watchdog"
    trigger:
      # Pump power off its normal curve for 20 min (tolerates transients)
      - platform: template
        value_template: >-
          {% set rpm = states('sensor.pump_rpm') | float(0) %}
          {% set power = states('sensor.pump_power') | float(0) %}
          {% set expected = 5.6e-8 * rpm**3 %}
          {{ rpm >= 1300 and expected > 0
             and (((power - expected) | abs) / expected) > 0.15 }}
        for: "00:20:00"
        id: hydraulic_anomaly
      # Panel left in service/timeout mode (e.g. after a power outage).
      # The integration also ships this as a built-in "Not in Auto" problem
      # binary sensor; trigger on that entity instead if you prefer.
      - platform: state
        entity_id: sensor.system_mode
        to:
          - service
          - timeout
        for: "00:30:00"
        id: panel_not_auto
      # IntelliCenter reconnected after being unreachable
      - platform: state
        entity_id: sensor.system_mode
        from: unavailable
        for: "00:03:00"
        id: reconnected
    action:
      - choose:
          - conditions:
              - condition: trigger
                id: hydraulic_anomaly
            sequence:
              - service: notify.mobile_app
                data:
                  title: "Pool: Possible Stuck Valve"
                  message: >-
                    Pump power has been off its normal curve for 20+ min:
                    {{ states('sensor.pump_power') }} W at
                    {{ states('sensor.pump_rpm') }} RPM. A valve may be stuck
                    in SERVICE mode — check the actuator MODE buttons.
          - conditions:
              - condition: trigger
                id: panel_not_auto
            sequence:
              - service: notify.mobile_app
                data:
                  title: "Pool: Panel Not in Auto"
                  message: >-
                    IntelliCenter has been in
                    '{{ states('sensor.system_mode') }}' mode for 30+ min.
                    Schedules and valves are not running automatically.
          - conditions:
              - condition: trigger
                id: reconnected
            sequence:
              - service: notify.mobile_app
                data:
                  title: "Pool: IntelliCenter Back Online"
                  message: >-
                    IntelliCenter reconnected after being unreachable — if this
                    was a power outage, verify the valve actuator LEDs show
                    AUTO (green), not SERVICE (yellow).
    mode: single
```

Notes:

- Entity names derive from your pool objects' names; substitute your own
  (e.g. `sensor.pump_rpm`/`sensor.pump_power` come from the pump's power/RPM
  sensors, `sensor.system_mode` from the System Mode sensor, whose states are
  exactly `auto`/`service`/`timeout`).
- The pump doesn't need a separate "running" check — `rpm >= 1300` already
  gates on it (an idle pump reports 0 RPM). The floor also keeps the check
  above the power sensor's 25 W rounding step, which at very low speeds
  (< ~120 W expected) would exceed the threshold on its own. The rounding can
  be turned off in the integration's options.
- IntelliFlo VS pumps report 0 GPM (no flow meter) — power-at-RPM is the
  usable signal. VSF/VF owners can additionally alert on abnormal GPM.
- The 15% threshold covers a real system's observed ±2% normal spread and
  ~11% worst-case steady-state excursions, plus headroom; start there and
  widen it if you get false alarms.
- Re-calibrate the constant after plumbing changes (new salt cell, filter,
  heater bypass, etc.).

## Troubleshooting

### Integration Not Discovered

If your IntelliCenter is not automatically discovered:

1. **Verify network connectivity**
   - Home Assistant and IntelliCenter must be on the same network/VLAN
   - Check that mDNS/multicast traffic is not blocked by your router or firewall
   - Some managed switches block multicast by default

2. **Check IntelliCenter network settings**
   - Verify the IntelliCenter has a valid IP address
   - Ensure the network cable is securely connected
   - Check the IntelliCenter display for network status

3. **Use manual setup**
   - Go to **Settings** → **Devices & Services** → **Add Integration**
   - Search for "Pentair IntelliCenter"
   - Enter the IP address manually

### Connection Failed

If the integration fails to connect:

1. **Verify the IP address**
   - Confirm the IP address is correct in your router's DHCP client list
   - Check the Pentair mobile app under Settings → System Information

2. **Test network connectivity**
   ```bash
   telnet <intellicenter-ip> 6681
   ```
   - If connection fails, check firewall rules
   - Verify no other device is using port 6681

3. **Check IntelliCenter status**
   - Ensure the IntelliCenter is powered on
   - Verify the network cable is connected
   - Check for any error indicators on the panel

4. **Power cycle the IntelliCenter**
   - Turn off power to the IntelliCenter for 30 seconds
   - Turn power back on and wait for it to fully boot
   - Retry the connection

### Entities Unavailable

If entities show as unavailable after initial setup:

1. **Check connection status**
   - Go to **Settings** → **Devices & Services**
   - Look for the IntelliCenter integration status
   - A red indicator means the connection is down

2. **Review Home Assistant logs**
   - Go to **Settings** → **System** → **Logs**
   - Filter for "intellicenter" to see relevant messages
   - Look for connection errors or timeouts

3. **Reload the integration**
   - Go to **Settings** → **Devices & Services**
   - Click the three dots (⋮) next to IntelliCenter
   - Select **Reload**

4. **Automatic recovery**
   - The integration automatically reconnects with exponential backoff
   - Wait a few minutes for automatic recovery
   - Check the circuit breaker hasn't opened (5 consecutive failures)

### Incorrect Values or Missing Entities

1. **Reload after configuration changes**
   - After changing pool equipment in IntelliCenter, reload the integration
   - New equipment may not appear until reload

2. **Unit mismatch**
   - If you change metric/imperial units on IntelliCenter, reload the integration
   - Temperature values may be incorrect until reload

3. **Equipment not supported**
   - Some equipment types may have limited support
   - Check the Supported Equipment section above
   - Open an issue on GitHub for unsupported equipment

4. **Frozen temperature or salt readings**
   - Some firmware notifies only the first subscribed name for a shared
     temperature, so a reading can freeze on a healthy connection; see the
     [issue #212 RCA](https://github.com/joyfulhouse/intellicenter/issues/212#issuecomment-6422806614)
   - Requires pyintellicenter 0.3.2 or later, which periodically reads back SENSE
     SOURCE/PROBE, body TEMP/LSTTMP, and IntelliChlor SALT (default every 60 seconds;
     bounds and batching follow the library's
     [reconciliation design](https://github.com/joyfulhouse/pyintellicenter/blob/v0.3.2/docs/ARCHITECTURE.md#authoritative-telemetry-reconciliation))
   - SOURCE and PROBE remain independent readings
   - Salt reconciliation is defensive; the cause of stale salt is unverified
   - Unit tests cover software propagation, not physical firmware behavior

### Enable Debug Logging

For detailed troubleshooting, enable debug logging by adding to `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.intellicenter: debug
    pyintellicenter: debug
```

After adding this configuration:
1. Restart Home Assistant
2. Reproduce the issue
3. Check logs at **Settings** → **System** → **Logs**
4. Download full logs for bug reports

### Getting Help

If you're still having issues:

1. **Check existing issues**: [GitHub Issues](https://github.com/joyfulhouse/intellicenter/issues)
2. **Open a new issue**: Include debug logs and your IntelliCenter model
3. **Community support**: [GitHub Discussions](https://github.com/joyfulhouse/intellicenter/discussions)

## Known Limitations

- **IntelliVibe Lighting**: IntelliVibe devices are app/cloud-only and are not exposed on the local IntelliCenter protocol, so they cannot be integrated. This is consistent across open-source IntelliCenter projects (see [#114](https://github.com/joyfulhouse/intellicenter/issues/114)).
- **Equipment Coverage**: Tested primarily with standard configurations. Some equipment may have limited testing.
- **Unit Changes**: Reload integration after changing metric/imperial on IntelliCenter.
- **Configuration Changes**: Reload integration after significant pool configuration changes.

## Development

```bash
# Clone repositories
git clone https://github.com/joyfulhouse/intellicenter.git
git clone https://github.com/joyfulhouse/pyintellicenter.git

# Install dependencies
cd intellicenter
uv sync

# Install pyintellicenter in dev mode
uv pip install -e ../pyintellicenter

# Run tests
uv run pytest

# Lint and format
uv run ruff check --fix && uv run ruff format
```

See [docs/](docs/) for architecture documentation and development guidelines.

The [Pentair Android app capability audit](docs/pentair-app-capability-audit.md)
documents an October 2026 baseline of gaps and conditional features found by
APK analysis. See the [local protocol findings](docs/pentair-app-local-protocol.md)
for evidence and links to the reproducible reverse-engineering workflow.

## Support

- **Bug Reports**: [GitHub Issues](https://github.com/joyfulhouse/intellicenter/issues)
- **Feature Requests**: [GitHub Issues](https://github.com/joyfulhouse/intellicenter/issues)
- **Discussions**: [GitHub Discussions](https://github.com/joyfulhouse/intellicenter/discussions)

## Support Development

This integration is built and maintained in my spare time, with real hardware and tooling costs behind every release. If it's useful to you, consider sponsoring the project or leaving a tip to help offset development and testing — it's genuinely appreciated and helps keep the project moving.

[![GitHub Sponsors][sponsors-shield]][sponsors] [![Ko-fi][kofi-shield]][kofi]

## License

GNU GENERAL PUBLIC LICENSE v3.0 - see [LICENSE](LICENSE) file for details.

## Quality Tier: Platinum Certified

This integration meets the **Platinum tier** quality standards for Home Assistant integrations - the highest level achievable.

**Platinum Requirements:**
- Fully async architecture with optimized performance
- Comprehensive type annotations (mypy strict mode)
- Detailed code documentation throughout
- Production hardening with circuit breaker and health monitoring

**Gold Requirements:**
- Full translation support (12 languages)
- Easy reconfiguration through the UI
- Comprehensive automated testing (685 tests)
- Extensive user-friendly documentation
- Automatic Zeroconf discovery

Plus all Silver and Bronze tier requirements met.

## Credits

This integration builds upon the excellent work of:

- **[@jlvaillant](https://github.com/jlvaillant)** - [Original intellicenter integration](https://github.com/jlvaillant/intellicenter) that pioneered Home Assistant support for Pentair IntelliCenter
- **[@dwradcliffe](https://github.com/dwradcliffe)** - [Enhanced fork](https://github.com/dwradcliffe/intellicenter) with connection fixes and improvements

We extend our sincere gratitude for their foundational work that made this integration possible.

---

<p align="center">
  <a href="https://github.com/omnigent-ai/omnigent"><img src="https://raw.githubusercontent.com/joyfulhouse/.github/main/assets/badges/built-with-omnigent.svg" alt="Built with Omnigent"></a>
  <br>
  <sub>Built with <a href="https://github.com/omnigent-ai/omnigent">Omnigent</a> — the open-source AI agent framework and meta-harness.</sub>
</p>

[releases-shield]: https://img.shields.io/github/v/release/joyfulhouse/intellicenter?style=for-the-badge
[releases]: https://github.com/joyfulhouse/intellicenter/releases
[license-shield]: https://img.shields.io/github/license/joyfulhouse/intellicenter?style=for-the-badge
[hacs-shield]: https://img.shields.io/badge/HACS-Default-41BDF5.svg?style=for-the-badge
[hacs]: https://github.com/hacs/integration
[hacs-repo-shield]: https://my.home-assistant.io/badges/hacs_repository.svg
[hacs-repo]: https://my.home-assistant.io/redirect/hacs_repository/?owner=joyfulhouse&repository=intellicenter&category=integration
[ci-shield]: https://img.shields.io/github/actions/workflow/status/joyfulhouse/intellicenter/ci.yml?branch=main&label=CI&style=for-the-badge
[ci]: https://github.com/joyfulhouse/intellicenter/actions/workflows/ci.yml
[quality-shield]: https://img.shields.io/badge/quality_scale-platinum-e5e4e2?style=for-the-badge
[quality]: https://www.home-assistant.io/docs/quality_scale/
[maintenance-shield]: https://img.shields.io/badge/maintainer-%40btli-blue.svg?style=for-the-badge
[maintenance]: https://github.com/btli
[sponsors-shield]: https://img.shields.io/badge/Sponsor-GitHub-EA4AAA.svg?style=for-the-badge&logo=githubsponsors&logoColor=white
[sponsors]: https://github.com/sponsors/btli
[kofi-shield]: https://img.shields.io/badge/Ko--fi-support-FF5E5B.svg?style=for-the-badge&logo=ko-fi&logoColor=white
[kofi]: https://ko-fi.com/bryanli
[omnigent-shield]: https://raw.githubusercontent.com/joyfulhouse/.github/main/assets/badges/built-with-omnigent.svg
[omnigent]: https://github.com/omnigent-ai/omnigent
