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
| `calibration` | [#185](https://github.com/joyfulhouse/intellicenter/issues/185) | Sensor `STATUS`/`CALIB` changes, the panel unit and firmware, the exact profile key looked up, and why a calibration control is or is not offered. The snapshot also shows `PROBE`/`SOURCE`; their changes are in `telemetry`, so frequent readings cannot push a `CALIB` change out of this section |
| `heaters` | [#183](https://github.com/joyfulhouse/intellicenter/issues/183) | Body `STATUS`/`HTMODE`/`HEATER`/`MODE`/`HTSRC` and heater `BODY`/`COOL` with the heater subtype |

The diagnostics download also has a `panel_object_list` section, with the option
on or off. It describes the object list the panel sent on the latest connect:
the number of `entries`, how many there were of each type, and the IDs of
entries `without_type`, which the integration cannot load. For #218, download
diagnostics after restarting Home Assistant with the schedule disabled. An ID
such as `SCH00` under `without_type` means the panel listed the schedule without
a type. If it is not there and `types` has no `SCHED`, the panel did not list it
as a schedule.

## What it does not do

- It sends no commands to the panel. Every write path stays exactly as gated
  as before.
- It does not see every message. Panel messages that arrive almost together are
  merged before they are recorded, keeping the newest value of each field. A
  brief change can be missed, and several receipts can count as one. Leave about
  a minute between changes while you capture.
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
    `after`. `before` is the value the panel last reported during this capture.
    The integration clears some fields itself on reconnect, such as schedule
    flags, and those local resets are not recorded. A reconnect that re-reports
    the same value is therefore not a change. `before_present: false` means the
    field had not been reported before, which is different from an empty or
    `NULL` value. Each section keeps
    its newest 200 changes, and `changes_dropped` counts older ones that were
    discarded.
    `MANOVR` is recorded for any object the integration tracks, because the
    object that owns it is not established. Empty values and echoed key names
    are skipped until that object first reports something else. The `snapshot`
    lists `MANOVR` only for system and clock objects;
    `advanced_settings_readback` has it for every tracked object that reported
    it.
  - `connection_events`: `snapshot_started` (a new connection is being read),
    `transport_lost` (immediate), `connected` and `disconnected` (as shown in
    Home Assistant).
  - `telemetry_receipts`: per field, `receipts` on the current connection,
    `first_receipt_seconds_after_snapshot_start`, `max_receipt_gap_seconds`,
    `last_received_at` and `last_changed_at`. Compare the gap with
    `telemetry_refresh.interval_seconds`.

## Privacy

The `evidence_capture` section uses object IDs (`SCH00`, `B1`) only. It does
not record names you typed (`SNAME`), the property name or the host. Recorded
field values longer than 64 characters are truncated. The calibration
`profile_key` is shown in full.

In the whole diagnostics file, these are redacted:

- the host, the property name and passwords
- the owner's name, email addresses and phone numbers
- the address, city, state, postal code, country and coordinates
- the system object's `SNAME`, an identifier that appears to be unique to your
  installation

The panel fields `NAME` and `STATE` are redacted on every object, because a
panel can use them for the owner. Friendly names are in the `SNAME` of the other
objects.

The `objects` section still includes the names you gave circuits, schedules and
other equipment, because reports are hard to follow without them. Redaction goes by field name, so it
cannot catch personal details typed into another field, such as a circuit name.
Check the file before you attach it to a public issue,
and replace anything you do not want to share.

## Subscription change while enabled

With the option on, the integration also subscribes to the body `HTSRC` field.
The Pentair app requests this field (static app analysis in #189), and one
panel has returned it ([pyintellicenter #15](https://github.com/joyfulhouse/pyintellicenter/issues/15#issuecomment-3779171689)).
Its meaning is not established, so no entity reads it. It appears only in
diagnostics: in this section and among the body's properties under `objects`.
With the option off, the subscription is unchanged.

What a panel returns for `HTSRC` on firmware that does not support it is not
verified. IntelliCenter commonly echoes the key name (`"HTSRC"`) as the value
of an unsupported field, so treat an echoed key name as "unsupported", not as
a source ID. If a firmware rejects or mishandles the request, turn the option
off and report it.
