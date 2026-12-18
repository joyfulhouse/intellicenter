# Evidence capture

Several open issues wait for the same kind of proof from a real panel. The
integration can now record that proof for you, so a report can be attached as
a single diagnostics download instead of hand-collected logs.

| Section | Issue | What it records |
| --- | --- | --- |
| `schedules` | [#218](https://github.com/joyfulhouse/intellicenter/issues/218) | Every tracked schedule field (`STATUS`, `ACT`, `DAY`, `TIME`, `TIMOUT`, `CIRCUIT`, `HEATER`, `LOTMP`, `SINGLE`, `DNTSTP`, `VACFLO`), with the value before and after each report |
| `telemetry` | [#214](https://github.com/joyfulhouse/intellicenter/issues/214) item 3 | Body `TEMP`/`LSTTMP`, sensor `PROBE`/`SOURCE` and IntelliChlor `SALT`: every receipt (changed or not), the first receipt after each reconnect, and the longest gap between receipts |
| `covers_and_freeze` | [#187](https://github.com/joyfulhouse/intellicenter/issues/187) | Cover `STATUS` (enablement) separately from `POSIT`/`NORMAL` (position), and circuit `FREEZE` |
| `advanced_settings` | [#186](https://github.com/joyfulhouse/intellicenter/issues/186) | `MANOVR`, `VALVE`, `HEATING`, `SASHP`, `SASHP2`, `TIMZON` and the clock `SOURCE`/`CLK24A`/`DLSTIM`, raw and whether the value is recognized |
| `calibration` | [#185](https://github.com/joyfulhouse/intellicenter/issues/185) | Sensor `STATUS`/`PROBE`/`SOURCE`/`CALIB`, the panel unit and firmware, the exact profile key looked up, and why a calibration control is or is not offered |
| `heaters` | [#183](https://github.com/joyfulhouse/intellicenter/issues/183) | Body `STATUS`/`HTMODE`/`HEATER`/`MODE`/`HTSRC` and heater `BODY`/`COOL` with the heater subtype |

## What it does not do

- It sends no commands to the panel. Every write path stays exactly as gated
  as before.
- It interprets nothing. A recorded value is what the panel reported, not proof
  of physical equipment state (a burner firing, a cover moving, a schedule
  actually running).
- It keeps everything in memory. Restarting Home Assistant or reloading the
  integration starts a new capture.

## How to capture

1. **Settings → Devices & services → Pentair IntelliCenter → Configure**, turn
   on **Record evidence for diagnostics (advanced)** and submit. The
   integration reloads.
2. Wait for the integration to reconnect, then note the time.
3. Do the thing the issue asks about, using the Pentair app or the equipment as
   you normally would. For example:
   - #218: disable a schedule in the Pentair app, wait a minute, then enable it
     again.
   - #214: leave Home Assistant running across a panel or network restart and
     note when the app showed each new temperature or salt reading.
   - #183: switch the heater mode in the app and note when the equipment
     actually started and stopped.
4. **Settings → Devices & services → Pentair IntelliCenter → ⋮ → Download
   diagnostics.**
5. Turn the option off again when you are done.

Attach the file to the issue together with your notes: the firmware version,
what you did and when (with time zone), and what you saw on the equipment or in
the app.

## Reading the `evidence_capture` section

- `snapshot`: the current value of each watched field and its local receipt
  (`age_seconds`, `current_connection`). Fields the panel has not reported are
  listed under `missing`. This part is present even when the option is off.
- `calibration_controls`: one reason per sensor. `no_verified_profile` means
  the firmware, sensor subtype and unit combination shown in `profile_key` has
  no device-verified offset bounds yet. That is the evidence #185 asks for.
- `advanced_settings_readback`: the raw value and whether it is a recognized
  canonical value.
- `timeline` (only while the option is on):
  - `changes`: per section, each change with `at` (UTC), `seconds_since_capture_start`,
    `connection` (increments on every reconnect), `before`, `before_present` and
    `after`. `before_present: false` means the field had not been reported
    before, which is different from an empty or `NULL` value. Each section keeps
    its newest 200 changes, and `changes_dropped` counts older ones that were
    discarded.
  - `connection_events`: `snapshot_started` (a new connection is being read),
    `transport_lost` (immediate), `connected` and `disconnected` (as shown in
    Home Assistant).
  - `telemetry_receipts`: per field, `receipts` on the current connection,
    `first_receipt_seconds_after_snapshot_start`, `max_receipt_gap_seconds`,
    `last_received_at` and `last_changed_at`. Compare the gap with
    `telemetry_refresh.interval_seconds`.

## Privacy

The section uses object IDs (`SCH00`, `B1`) only. Names you typed (`SNAME`),
the property name and the host are not recorded, and the rest of the download
keeps its existing redaction. Values longer than 64 characters are truncated.

## Subscription change while enabled

With the option on, the integration also subscribes to the body `HTSRC` field.
The Pentair app requests this field (static app analysis in #189), and one
panel has returned it ([pyintellicenter #15](https://github.com/joyfulhouse/pyintellicenter/issues/15#issuecomment-3779171689)).
Its meaning is not established, so no entity reads it; it appears only in this
section. With the option off, the subscription is unchanged.
