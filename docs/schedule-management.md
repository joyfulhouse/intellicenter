# Panel schedule management

Schedule switches and running sensors are read-only. Panel-resident
create/edit/delete actions and forms are
blocked on the validated library contract in
[pyintellicenter #99](https://github.com/joyfulhouse/pyintellicenter/issues/99).
This is the schedule workstream of [#188](https://github.com/joyfulhouse/intellicenter/issues/188),
not completion of the overall tracker.

## Current behavior and evidence limit

Since 3.13.2, `PoolSchedule` switches show the panel's STATUS without an
optimistic override. Both turn-on and turn-off raise an error and send nothing.
The switches retain their unique IDs and remain disabled by default. Use the
Pentair app to enable or disable schedules. The running sensor uses ACT, a
distinct observation. Missing or malformed states remain unknown.
After reconnect, each flag stays unknown until reported on the new connection.
An omitted STATUS is not evidence that the schedule has been disabled, and an
omitted ACT does not establish that it stopped running.
Circuit/day/time/heating details are observations, not an editable schema.
Time getters return panel values unchanged, without timezone conversion.

In [#218](https://github.com/joyfulhouse/intellicenter/issues/218), a schedule
still ran on firmware 3.014 after HA showed it as disabled. Do not restore
the generic STATUS write. A toggle needs a validated library operation,
independent readback confirming the requested state, and tests for ignored
writes, rejection, timeout and reconnect without false success.

One owner capture on firmware IC 3.014 (3.14.0b1, 22 December 2026 UTC) shows
what the panel reported when the Pentair app disabled a schedule. Four fields of
the same object changed in one update: `STATUS` ON to OFF, `TIME` 23,00,00 to
00,00,00, `TIMOUT` 06,00,00 to 00,00,00, and `LOTMP` 47 to 78. The other fields
the capture records did not change. It does not record names; the owner reported
that the schedule's name read "Unassigned" afterwards. The app-side enable was
not captured, and neither was the app's request, so this does not establish a
write command.

The same owner reported that a schedule already disabled when Home Assistant
starts does not appear at all: no `SCHED` object was loaded, and toggling it in
the app produced no reports. Whether the panel omits such a schedule or returns
it without a type is not established; the `panel_object_list` section of the
diagnostics download answers that (see [evidence capture](evidence-capture.md)).
Its entities stay unavailable until the
schedule is enabled in the app and the integration then reconnects or is
reloaded. If a schedule goes missing on a reconnect while Home Assistant is
running, its entities are removed. They come back with the same entity ID and
customizations when the panel reports the schedule again after a reconnect or
reload.

The Pentair Pool app contains schedule creation, parsing and deletion paths,
but static builders do not establish firmware support or a safe HA form.
The issue, repository history and app-analysis PRs contain no qualifying
schedule mutation round-trip capture. See the library's
[evidence matrix and capture requirements](https://github.com/joyfulhouse/pyintellicenter/blob/main/docs/SCHEDULE_MANAGEMENT.md)
for exact reproduction anchors and missing evidence. No new live writes were
performed for this workstream.

## Delivery requirements

1. Qualify firmware-specific create/edit/delete APIs in the library first.
   Resolve TIME/TIMOUT versus START/STOP, weekday encoding, overnight rollover,
   panel timezone/DST and sun-relative behavior, and heating references/units.
   Vacation configuration requires separate established semantics; the existing
   vacation on/off switch does not establish dates or duration.
2. Once a compatible library is published through an authorized release, expose
   actions with suitable forms for supported operations only. Select the config
   entry and panel object explicitly; names alone are ambiguous. Use capability
   validation for time expressions, circuit/body/heater references and optional
   heating fields. Do not accept arbitrary protocol keys in a form.
3. Await the library operation and propagate rejection and unavailable/unsupported
   errors as actionable HA errors. An uncertain create needs reconciliation and
   explicit resolution, not a retry button that blindly sends another create.
   An acknowledgement is not confirmation that equipment ran.
4. Let observed model membership and subscriptions create/retire entities through
   the existing lifecycle. Keep unique IDs of existing schedule switches/sensors;
   edits must not replace them. Do not optimistically invent a schedule or remove
   one after an unconfirmed delete. Preserve unknown fields and unknown state.
5. Test supported/unsupported firmware, field validation, timezone differences,
   rejection, uncertain outcomes, concurrent creates, reconnect, subscriptions,
   removal and identity preservation against the actual library interface.
   Run the published-library contract test and matching local-library tests before
   shipping a cross-repository feature; do not pin an unpublished version.

No CRUD service or form is registered by this documentation increment. Existing
synthetic tests verify current software behavior; they are not panel fixtures.
The exact remaining dependency is the authorized, sanitized firmware-specific
read/create/read/edit/read/delete and lifecycle evidence listed in the library
document, followed by its validated API implementation and compatible release.
