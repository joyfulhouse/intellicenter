# Changelog

All notable changes to the Pentair IntelliCenter integration will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Pump power sensors report the panel's value instead of rounding it to the
  nearest 25 W, so gradual changes stay visible on low-wattage pumps. They
  update more often as a result.

## [3.16.0] - 2026-12-29

Tested against simulated panels, not a real Pentair 900 MHz link. Enabling or
disabling a schedule from Home Assistant is still unsupported, and a schedule
that is disabled at startup can still be missing (#218). If Home Assistant
previously showed a **Discovered** card for the panel's new identity and you
clicked **Ignore**, stop ignoring that discovery first or Reconfigure will
report `already_configured`.

### Added

- Reconfigure now offers an explicit confirmation step (`reconfigure_confirm_identity`)
  when a panel reports a changed system identity — for example after switching
  to a Pentair 900 MHz network link — allowing in-place `unique_id` migration
  that preserves existing entity IDs, recorder history, and automation
  references while still refusing silent rebinding (#244).

## [3.15.0] - 2026-12-24

Not tried on a real panel. Enabling or disabling a schedule from Home Assistant
is still unsupported, and a schedule that is disabled at startup can still be
missing (#218).

### Added

- Downloaded diagnostics have a `panel_object_list` section: how many objects of
  each type the panel listed on the latest connect, and the IDs of any it listed
  without a type. It helps find why a schedule that is disabled at startup is
  missing, without debug logging (#218).

### Changed

- Require `pyintellicenter==0.5.1`, which reads and writes panel messages with
  Python's built-in `json` instead of `orjson`.

### Fixed

- Reconfiguring the integration with a new address reconnects once instead of
  twice, and Home Assistant no longer logs a warning about an update listener.
  Rediscovering a panel at a new address could also reconnect twice. Renaming the
  integration entry no longer reconnects (#214).
- Options changed while the integration is retrying its connection are used for a
  new attempt at once (#214).
- Water heater setpoints outside the displayed minimum and maximum, after rounding
  to a whole degree, are refused with a clear error and nothing is sent to the
  panel. Home Assistant does not check this itself, so an automation could send
  113 °F with a 104 °F maximum.

### Security

- The integration no longer uses `orjson`, whose releases have security advisories
  without a fix. Home Assistant still installs `orjson` itself; since 2026.12.2 it
  redirects its use to a patched fork.

### Documentation

- Record that `HTSRC` named an idle heater on firmware IC 3.014, so it does not
  prove that a heater is running (#183).

## [3.14.0] - 2026-12-23

First stable release of the 3.14 series. It includes everything in 3.14.0b1
below, plus the following. Enabling or disabling a schedule from Home Assistant
is still unsupported (#218).

### Changed

- Require the stable `pyintellicenter==0.5.0`.
- The refusal messages for manual operation priority and invalid stored
  calibration describe the panel's last report more accurately (#185, #186).

### Fixed

- Fractional temperature setpoints are rounded to the nearest whole degree
  instead of rounded down. They occur when Home Assistant and the panel use
  different units: setting 32 °C on a Fahrenheit panel now sends 90 °F instead
  of 89 °F. The maximum temperature number is shown in whole degrees, so
  re-sending it in Celsius can still move it by 1 °F.
- Downloaded diagnostics redact the owner's name, email addresses, phone
  numbers, address and coordinates if a panel sends them. The integration does
  not request these fields. Equipment names (`SNAME`) are still included.
- Downloaded diagnostics also redact the system object's `SNAME`, an identifier
  that appears to be unique to the installation. Reported in #218.

### Documentation

- Record what firmware IC 3.014 reported when the Pentair app disabled a
  schedule, and that a schedule disabled at startup may not appear (#218).

## [3.14.0b1] - 2026-12-21

### Added

- Opt-in **evidence capture** (integration options, off by default). The
  diagnostics download gains an `evidence_capture` section with timestamped
  before/after panel reports for schedules (#218), telemetry recovery after
  reconnects (#214), cover and freeze fields (#187), advanced settings (#186),
  sensor calibration including why no control is offered (#185), and heater
  source fields including read-only `HTSRC` (#183). It sends no commands. See
  [docs/evidence-capture.md](docs/evidence-capture.md).
- Downloaded diagnostics include local field receipt ages for restriction
  dependencies, without assuming the panel data is fresh (#187).
- Configure the periodic temperature and salt readback interval (30–900 seconds)
  or disable it in integration options. The default remains 60 seconds (#214).
- The physical heater diagnostic has `activity_reason` and `considered_bodies`
  attributes explaining why it is off or unknown. Its state is unchanged and
  never reports on without source evidence (#183).

### Changed

- Refused manual operation priority and calibration writes now say why they
  were refused (not connected, unrecognized or ambiguous MANOVR readback,
  unverified calibration profile, unhealthy sensor, missing stored CALIB
  readback, or a malformed or out-of-range stored CALIB). Previously these
  reported a generic command failure or "unavailable", although nothing had
  been sent. Home Assistant skips ordinary service calls to entities that are
  already unavailable, so those calls do not show these messages (#185, #186).
- Include the full GPL license in the downloadable integration ZIP.
- Use pyintellicenter 0.4.0 for serialized telemetry reconciliation.
- Document the Pentair app capability audit and the evidence required
  before enabling schedule changes (#188, #218).

### Fixed

- Schedule enabled and running states now show unknown when reconnect
  omits the corresponding field. Removed or replaced schedules no longer
  report a false disabled state. Toggling remains unsupported (#218).
- Climate and water heater entities use native temperature properties on
  Home Assistant 2026.11 and later, avoiding deprecation warnings while
  preserving display-unit conversion on older installations (#217).

## [3.13.2] - 2026-12-09

### Fixed

- The schedule enable/disable switch no longer pretends to work (#218).
  IntelliCenter acknowledges the `SCHED.STATUS` write it sent but never
  applies it, so the switch showed OFF while the schedule kept running. The
  switch now always shows the panel-reported state, and turning it on or off
  raises an error without sending anything. Use the Pentair app to enable or
  disable schedules until the panel's real command is captured. The entity
  and its ID are unchanged.

## [3.13.1] - 2026-12-06

### Fixed

- Color Sync was always refused on real panels, because their firmware
  version reads `IC: 1.064 , ICWEB:...` and was compared verbatim to `1.064`
  (pyintellicenter #134).
  - The integration's eligibility check now asks pyintellicenter's
    `get_light_group_capabilities()` instead of duplicating the gate.
  - The integration now requires `pyintellicenter==0.3.4`, which parses the
    IC version in both library gates. Every other Sync gate is unchanged.
  - The physical result of Sync on GloBrite fixtures is still unmeasured on
    hardware.

## [3.13.0] - 2026-12-06

### Changed

- Require stable `pyintellicenter==0.3.3`. 3.13.0b1 soaked about 9.5 hours in
  production on HA 2026.12.0 with firmware 1.064. It reloaded cleanly across
  five HA restarts with zero failed requests. No panel outage occurred, so
  `intellicenter_reconnected` was covered by tests only, not exercised on
  hardware.

### Documentation

- Corrected GloBrite guidance with owner-authorized device results
  (pyintellicenter #132):
  - `effect` updates within about 1 s, but the light takes about 16 s to
    change. Wait at least 30 s before turning it off or sending another
    effect.
  - Re-sending the current effect is ignored. A different effect repairs a
    desync.
- Replaced the Color Sync recovery recipe with a production-derived,
  scrubbed sample: an `intellicenter_reconnected`-driven "colour unverified"
  automation and a per-light re-sequence script.
- Documented that Color Sync is currently refused on real panels
  (pyintellicenter #134).

## [3.13.0b1] - 2026-12-06

### Changed

- Require `pyintellicenter==0.3.3b1` (outage record and colour-state docs, #132).

### Added

- `intellicenter_reconnected` event, fired after every panel-connection outage,
  with `disconnected_at`, `reconnected_at` and `outage_seconds`. The most recent
  outage is also included in diagnostics. IntelliCenter cannot report a panel
  restart, so automations should treat each event as a possible power loss.
  Example: marking GloBrite colours unverified (pyintellicenter #132).

### Documentation

- A light's `effect` is the last commanded effect, not a measurement. Added a
  Color Sync recovery recipe for individually driven GloBrite members: turn
  both off, sync, turn the group off, restore each member. Clarified that the
  Sync prestate includes the group itself.

## [3.12.2] - 2026-10-27

### Documentation

- Document panel alert-preference configuration dependencies, critical/unknown
  flag preservation, verified readback, and offline/entity lifecycle requirements
  (#188, pyintellicenter #102). Preference controls remain unavailable.

### Fixed

- Reconcile stale temperature aliases and IntelliChlor salt through periodic
  authoritative readback with pyintellicenter 0.3.2. Push updates remain the
  immediate path; the default reconciliation interval is 60 seconds (bounds
  and batching follow the library design). SOURCE and PROBE remain independent.
  Salt staleness has not been attributed to the same cause; see the
  [issue #212 RCA](https://github.com/joyfulhouse/intellicenter/issues/212#issuecomment-6422806614).
  Software tests do not validate physical firmware behavior.
- Redact local permission credentials recursively in Home Assistant diagnostics,
  including mixed-case keys and the unloaded-entry path; omit potentially
  sensitive exception text. Raw controller/model values remain unchanged.

## [3.12.1] - 2026-10-23

### Changed

- Pin published pyintellicenter 0.3.1 for diagnostic password masking and
  rejected-payload redaction, preserving raw protocol values and capability gates.
- Restriction context now explicitly reports unverified field freshness while
  connected, including after partial updates and reconnects, independently of
  measured equipment state.

### Fixed

- Physical heater diagnostics now return unknown for active or incomplete body
  telemetry instead of treating selected sources, HCOMBO modes, or cooling as
  confirmed physical heating. Known inactivity remains off; entity IDs are
  preserved. Source attribution still requires hardware captures; see
  [heater evidence limits](docs/heater-activity-attribution.md).

## [3.12.0] - 2026-10-22

### Changed

- Promote the 3.12 beta series to stable and pin pyintellicenter 0.3.0, the
  stable release of the soaked 0.3.0b1 protocol implementation.
- Production evidence spans October 20 at 18:46 UTC through October 22 at
  17:21 UTC on Home Assistant Yellow / HA 2026.10.2, including two scheduled
  circulation cycles and an intervening HA restart. All 70 enabled entities
  remain present; the two previously unknown covers remain unknown. Pool/spa
  setpoints and the separation of selected heater operation from actual
  heating status are preserved. See [production evidence](docs/PRODUCTION_SOAK_3.12.0.md)
  for counter boundaries, observations, and limitations.
- Includes guarded manual priority, optional read-only advanced-setting
  diagnostics, explicit unknown restriction dependencies, and the heater
  activity display fixes described in the beta entries below.
- Firmware installation, group commissioning, unverified calibration, and
  broader light actions remain disabled pending device evidence. The soak
  does not validate active heating, forced reconnects, service-mode/MANOVR
  writes, calibration, firmware installation, or commissioning.


## [3.12.0b2] - 2026-10-20

### Added

- Separate guarded manual-priority (MANOVR) control and optional read-only advanced-setting diagnostics (#190).
- Read-only freeze, cover, and unresolved restriction context for operational equipment (#191).
- Staged sensor calibration numbers with explicit temperature-delta conversion and verified readback (#192). Hardware support remains empty; no calibration controls are activated.

### Changed

- Pin the beta to pyintellicenter 0.3.0b1 so installations exercise the reviewed library APIs and lifecycle changes.
- Firmware installation, group commissioning, unverified calibration, and broader light actions remain disabled pending device evidence.

### Fixed

- Invalidate advanced settings immediately on disconnect, including fast reconnects that bypass the delayed announcement (#193).
- Reject stale calibration responses across newer observations or reconnects, while recognizing fresh unchanged offsets (#192).
- **Heater activity display** (#182) - Preserve the selected gas/heater operation while showing panel-reported activity through a dynamic icon and an always-present `heating_status` attribute (`heating`, `idle`, `off`, `unknown`, or `cooling` for an assigned cooling heater). Missing or malformed activity telemetry no longer claims heating. Dashboards can show mode and activity separately; automations that tested for an absent `heating_status` should now test for `off`.

## [3.12.0b1] - 2026-10-15

### Added

- **Connection status sensor** (#178, #180) - An enabled diagnostic binary sensor reports the observed local transport connection. It stays available during a detected disconnection; startup/setup failures remain unavailable. This measures transport connectivity, not panel power or complete model synchronization.

### Fixed

- **Manual service mode** (#177) - Map the panel's `SYSTEM SERVICE=MANUAL` value to `service`, so System Mode and the Not in Auto problem sensor correctly reflect maintenance mode.

### Changed

- **Requires pyintellicenter >= 0.2.3** - Includes the released fixes for notification overflow ordering, retries after transient dynamic subscription failures, and bounded request/keepalive waits.
- This beta is intended for hardware validation of service mode, connection loss/recovery, and the updated protocol library before a stable integration release.

## [3.11.1] - 2026-09-08

### Changed

- **Service calls now wait for panel acknowledgement** ([#139](https://github.com/joyfulhouse/intellicenter/pull/139), [#150](https://github.com/joyfulhouse/intellicenter/pull/150); fixes #133, #143) - Switch, cover, climate, number, select, and dimmer-light handlers previously returned before the panel command completed, and the fire-and-forget path could only log a connection loss, timeout, or rejection after Home Assistant had reported success. These handlers now await the shared command path and raise `HomeAssistantError` when the panel does not acknowledge the change; failed optimistic state is rolled back. Automations that relied on fire-and-forget completion will now see those errors.
- **Unload and climate acknowledgement regressions are asserted directly (tests only)** ([#152](https://github.com/joyfulhouse/intellicenter/pull/152); fixes #140, #144) - The unload test only checked that `async_stop` was called, while the acknowledgement matrix omitted climate preset selection and the no-current-heater fallback. It now asserts that teardown is awaited and exercises both missing climate branches, preventing a dropped `await` from passing unnoticed.
- **Awaited climate control and unload ordering coverage completed (tests only)** ([#159](https://github.com/joyfulhouse/intellicenter/pull/159); fixes #153, #154) - The acknowledgement matrix still omitted climate's valid-current-heater branch, and an `assert_awaited_once` could not distinguish completed teardown from a spawned task. The matrix now covers that heater path, and the unload test requires an asynchronously yielding stop to finish before unload returns.

### Fixed

- **Failed platform unloads preserve the live coordinator** ([#137](https://github.com/joyfulhouse/intellicenter/pull/137); fixes #135) - `async_unload_entry` stopped the coordinator even when Home Assistant failed to unload a platform, leaving surviving entities attached to a torn-down connection and logging a misleading success. Coordinator teardown now runs only after all platforms unload successfully, so a failed unload can be retried without losing live updates.
- **Deferred entity builders survive ordinary updates before backfill** ([#138](https://github.com/joyfulhouse/intellicenter/pull/138); fixes #134) - A runtime-added object's single redispatch opportunity was consumed by any subsequent notification, so a `STATUS` change racing ahead of attribute backfill could permanently suppress pump telemetry and dependent controls. Redispatch bookkeeping now tracks newly arrived monitored keys and keeps retrying as keys arrive, while object removal prunes the pending state.
- **Falsy-first runtime telemetry creates its entity when usable** ([#149](https://github.com/joyfulhouse/intellicenter/pull/149); fixes #142) - Deferred-builder tracking treated a present but empty telemetry key as complete, so a runtime-added pump whose first power, speed, or flow value was empty never gained that sensor when the value became truthy. Empty tracked keys now remain pending until their first usable value and then trigger one redispatch.
- **Dimmer failures and optimistic echoes reconcile correctly** ([#150](https://github.com/joyfulhouse/intellicenter/pull/150); fixes #143, #145) - Brightness was the final fire-and-forget service path, a `LIMIT`-only dimmer echo could leave optimistic state stuck, and dependency-resolution fallback skipped water-heater memory side effects. Brightness now uses the awaited on/off command helper, dimmers treat `LIMIT` as an authoritative echo, fallback refreshes retain `isUpdated` side effects, and the obsolete fire-and-forget wrappers are removed.
- **Initial-connect telemetry gets the same deferred backfill as runtime additions** ([#157](https://github.com/joyfulhouse/intellicenter/pull/157); fixes #155) - Objects present at startup never entered deferred-builder bookkeeping, and slotted `OBJTYP`/`SUBTYP` fields made completeness checks impossible for tracked equipment such as pumps. Startup now seeds genuinely incomplete objects through the shared redispatch helper, excludes slotted fields from completeness, and prunes resolved entries.
- **Runtime redispatch bookkeeping stays bounded to incomplete objects** ([#160](https://github.com/joyfulhouse/intellicenter/pull/160); fixes #158) - Runtime discovery briefly parked even fully populated objects in the pending maps. It now applies the same incomplete-only filter as initial setup, while legitimately missing attributes remain pending only until the object is completed or removed.
- **Structural refreshes avoid duplicate heater scans** ([#165](https://github.com/joyfulhouse/intellicenter/pull/165); fixes #164) - The shared base entity now invalidates the add-time cache in `async_added_to_hass` before `super()` (applying to all entities), and climate and water-heater entities skip `LISTORD` nulling during structural refresh so a structural push performs one heater scan.

### Performance

- **Push updates target only interested entities** ([#141](https://github.com/joyfulhouse/intellicenter/pull/141); fixes #136) - Every ordinary push previously scanned the full pool model and invoked every entity listener before each entity discarded unrelated changes. The coordinator now indexes object and cross-object dependencies, performs direct changed-object lookups, and routes ordinary updates only to interested listeners; structural and connection changes still rebuild the index and broadcast safely.
- **Repeated model scans are cached across structural epochs** ([#151](https://github.com/joyfulhouse/intellicenter/pull/151); fixes #146) - Entity-name reads and water-heater state access repeatedly traversed the model, while circuit subtype changes could leave friendly-name and light-show dependency caches stale. Same-kind counts and heater lists are now cached, structural invalidation refreshes them, and `SUBTYP` changes rebuild dependency edges before rendering.
- **Entity caches refresh at registration and avoid repeated climate heater scans** ([#163](https://github.com/joyfulhouse/intellicenter/pull/163); fixes #161, #162) - A name cache primed before coordinator-listener registration could miss the next structural invalidation, and climate preset reads rescanned all heaters on every access. Registration now clears pre-listener name counts, while climate heater lists are cached and invalidated on structural or ordering changes without changing preset behavior.

## [3.11.0] - 2026-08-30

### Changed

- **Toolchain: ruff 0.16 and mypy 2.x adopted** (#125) - The lint/type toolchain pins were held back (`ruff<0.15`, `mypy<2`) because ruff 0.15's formatter rewrote multi-exception handlers to Python 3.14-only PEP 758 syntax and mypy 2.x was believed to reject Home Assistant's syntax. The real blocker was the formatter target: with an explicit `target-version = "py313"` (matching the oldest supported Home Assistant's Python), ruff 0.16.5 leaves all shipped code untouched and 3.13-safe, and mypy 2.3.1 passes the strict configuration with zero errors. Pins, lock, and pre-commit hooks updated; the only mechanical reformat landed in one test file and documentation code fences. No functional changes.

### Fixed

- **Heater turn-on came back at the panel's reset setpoint (e.g. 47°)** (#118) - Turning a heater on from Home Assistant only wrote the heat source (`HEATER`/`MODE`) and never the setpoint, and some firmwares reset a body's `LOTMP` while its heat source is Off (the panel hides its setpoint UI in that state) - so the body came back heating toward the panel's reset value instead of the previous target. The water heater now remembers the last active setpoint - mirroring the existing last-operation memory, persisted across restarts in the panel's native unit - and writes it back on every Home Assistant off→on transition: merged into the same atomic change set for standard and HCOMBO heat sources, and as a follow-up write for solar modes. Setpoint pushes that arrive while the heat source is off are deliberately ignored, since those are exactly the panel-side resets being guarded against; a remembered value that falls outside the panel's current setpoint limits (a metric/English flip) is discarded rather than clamped. Thanks to @snakeeyes5 for the report.
- **Dependent entities now retired when their equipment is removed** (#124) - Ghost-equipment removal (#113) only retired the entities *of* a deleted object; entities whose existence merely depended on it survived as permanent ghosts - a body's water heater after its last heater was deleted, a pump circuit's mode select and speed/flow numbers after the parent pump was deleted, and an IntelliChlor per-body output number after that body was deleted. The water_heater, select and number platforms now re-run their entity builders after a removal and retire tracked entities the builder no longer produces; the remaining platforms deliberately stay on own-object retirement because their builder predicates are not provably stable - sensor and friends gate on live telemetry values that can legitimately read empty, and climate's cooling-capability check accepts the heater `COOL` attribute, whose semantics are firmware-ambiguous between configuration and live cooling action (so a climate entity left behind by a deleted heat pump remains the one accepted ghost - reload the integration to retire it). Every platform additionally refreshes surviving entities' cross-object state, so a light group drops its color-effect capability when a member light is deleted. New-equipment dispatch now rebuilds over the full model, so a dependent entity (e.g. that IntelliChlor output number) is also recreated when its removed dependency returns. Known caveat: a heater deleted *and* replaced within a single reconnect retires and recreates the body's water heater (registry customizations are lost) because the replacement's body wiring only backfills after the removal dispatch - rare, and strictly better than a permanent ghost.

## [3.10.2] - 2026-08-30

### Fixed

- **Deprecated ppm constant warning** (#123) - Home Assistant 2026.7 deprecated `CONCENTRATION_PARTS_PER_MILLION` (removal in 2027.8), which the IntelliChem/IntelliChlor ppm sensors and numbers imported, logging a deprecation warning at startup on current cores. The unit now resolves to `UnitOfRatio.PARTS_PER_MILLION` on 2026.7+ with a fallback to the legacy constant on older cores, so the supported Home Assistant floor is unchanged. The development/test environment was updated from Home Assistant 2026.5.4 to 2026.8.3 to match.

## [3.10.1] - 2026-08-30

### Fixed

- **Entities from the pre-fork integrations were not adopted** - Replacing the jlvaillant or dwradcliffe integration with this one left every entity behind. Those integrations build their `unique_id` as `<entry_id><objnam>` with no separator while this one joins the two with an underscore, and because both ship the same `intellicenter` domain and config-flow `VERSION = 1`, Home Assistant keeps the existing config entry and never runs a migration - so no entity's unique_id matched. The old registry entries were left as unavailable and every entity returned as a `..._2` duplicate, silently breaking the automations, dashboard cards and history that referenced them. Legacy unique_ids are now rewritten in the entity registry during setup, so entities keep their `entity_id`, name, area and customizations.
- **Pumps always reported as running** (#112) - A pump's binary sensor read `on` whether or not the pump was turning. IntelliCenter sets a pump's `STATUS` to `10` while the pump is *enabled*, not while it is running, so on variable-speed pumps STATUS sits at `10` at 0 RPM. The panel also never pushes `STATUS` for a pump - only the `RPM`/`PWR`/`GPM` telemetry - so the sensor never updated when a pump started or stopped either. Running state is now derived from whichever of those three the pump publishes, and the entity updates on the same attributes. Single-speed pumps publish none of them and keep the previous STATUS behaviour; existing pump entities carry over unchanged. Thanks to @sheyman1 for the report.

## [3.10.0] - 2026-08-30

Stable release promoting 3.10.0b3, after a clean six-day soak on production Home Assistant (integration loaded, zero warnings/errors, all entities healthy). No code changes since 3.10.0b3 — see the 3.10.0b3 section below and the 3.10.0b1/b2 pre-release notes for everything new since 3.9.1: the 2026-07 feature batch (schedules, egg timers, all-circuit switches, dimmer brightness, MagicStream services, chemistry/heat/diagnostics/pump entities), the cover availability fix, Color Sync, and the pyintellicenter 0.2.2 adoption.

## [3.10.0b3] - 2026-08-23

### Added

- **Color Sync light-group action** (#93) - Added the blocking `intellicenter.color_sync` service for complete light groups with exactly two distinct GloBrite members on firmware 1.064, available over TCP and WebSocket.
- **Ghost-equipment entity removal** (#113) - Equipment deleted at the panel is now removed from Home Assistant at runtime. pyintellicenter 0.2.0 reconciles the pool model against the authoritative snapshot on every connect and reconnect and reports pruned objects as removal entries; the integration removes the corresponding entities from the entity registry, so they no longer linger as unavailable ghosts until a restart. Equipment that is later re-added is detected as new and gets fresh entities. Known limitation: entities that merely *depend* on removed equipment (e.g. a body's water heater entity after its last heater is deleted) are not retired automatically - reload the integration after deleting such equipment.

### Changed

- **Requires pyintellicenter >= 0.2.2** (#113, #114) - Adopts the 0.2.x connection-handler API: `async_unload_entry` and Home Assistant shutdown now await the full controller teardown (`astop()`), so an unload or reload can never race a half-closed connection; model updates flow through the `subscribe()` API (the handler subclass keeps lifecycle events only); and equipment deleted at the panel is removed at runtime (see "Ghost-equipment entity removal"). Entity availability now **delegates to the handler's `connected` property**, which on pyintellicenter 0.2.2 reflects the live transport during a reconnect's in-`start()` backfill dispatch - so entities render available as the reconnect's fresh state fans out, with no spurious "unavailable" flicker. (An earlier revision kept a separate callback-driven flag because pyintellicenter 0.2.0/0.2.1 set the handler flag only *after* that dispatch, which would have flickered every entity unavailable on each reconnect; pyintellicenter 0.2.2 (#89) fixed the library and this re-adopts delegation.) Also picks up the library's notification burst batching, per-frame overflow coalescing, discovery rewrite, and hot-path performance fixes.
- **Requires pyintellicenter >= 0.1.22** (#93) - The Color Sync action uses the protocol library's blocking authoritative lifecycle: it observes the physical action, continues through a 60-second post-terminal window, and performs a final controller read while isolating other mutations on the Home Assistant connection.

### Fixed

- **Light-group parent modeling** (#93) - Real `CIRCUIT` light-group parents are no longer confused with `CIRCGRP` membership rows, preventing row-derived duplicate entities while preserving ordered group membership.

## [3.8.1] - 2026-07-05

### Fixed
- **System Mode showed "Unknown" in service/timeout mode** (#80) - IntelliCenter reports the timed service mode on the SYSTEM object's `SERVICE` attribute as the misspelled protocol string `TIMOUT` (no "E"). The System Mode sensor normalized it to `timout`, which is not one of the `auto`/`service`/`timeout` enum options, so it fell through to Unknown while the panel was actually in service/timeout mode. Raw `SERVICE` values are now resolved through an alias map, so both `TIMEOUT` and the hardware spelling `TIMOUT` map to `timeout`. `AUTO` and `TIMOUT` are now hardware-confirmed. Thanks to @nall for the report and the hardware-confirmed protocol string.

## [3.8.0] - 2026-06-22

### Added
- **Body "Last Temp" sensor** (#75) - Each body of water (Pool, Spa) now exposes a "Last Temp" temperature sensor (e.g. "Pool Last Temp") reading the IntelliCenter body's `LSTTMP` (last recorded temperature), enabled by default. Unlike the physical Water Sensor - whose probe sits in an above-ground pipe and reads colder when the pump is off - the Last Temp value latches the last circulating temperature, so it stays steady while the pump is idle. This restores the "last temp" entity that the original dwradcliffe integration provided. Thanks to @sheyman1 for the request.

### Fixed
- **Stale availability after connection changes** (#72) - Entities not named in the most recent push update could stay `available` with stale values through an outage, or remain `unavailable` after a reconnect. Connection-state changes now fan out to every entity (rendered from the live model) and drop optimistic state, so a command issued around a disconnect can no longer wedge the UI.
- **Pool covers missing on real hardware** (#72) - External-instrument pool covers (`EXTINSTR`) were never admitted into the production pool model, so the cover platform created no entities on actual systems (tests passed only because fixtures used the library's all-attributes default). Covers are now tracked and created, and `is_closed` reports unknown instead of fabricating "closed" when status is missing. Test fixtures were realigned to the production attribute map.
- **Config flow crash on a failed discovered unit** (#72) - Selecting a Zeroconf-discovered unit that then failed to connect escaped the flow as a generic "unknown error" (HTTP 500). The discovery step now re-shows the picker with a `cannot_connect` error, and slow-but-reachable panels (IntelliCenter timeout/command errors) are mapped correctly instead of surfacing as "unknown".
- **Body temperature limits ignored panel units; spa min-temp typo** (#72) - A shared `body_temperature_limits()` helper (40-104 °F / 5-40 °C) now backs water_heater, climate, and the HITMP "Max Temperature" number, replacing three drifted copies. Fixes a long-standing dropped-zero bug where the spa water_heater minimum was 4 °F instead of 40 °F (out-of-range setpoints reached the panel verbatim), and makes the HITMP number usable on METRIC panels (it previously rejected every valid Celsius setpoint and rendered values unconverted).
- **Defensive parsing and runtime backfill** (#72) - Malformed integer attributes no longer crash platform setup or live property reads (a bad pump flow value skips that sensor instead of killing every sensor; unparseable heater sort keys sort last). Equipment added at runtime is re-dispatched after the controller backfills its tracked attributes, so attribute-gated entities (pump power/RPM/GPM, pump limits) are created on the first update rather than skipped. <!-- codespell:ignore unparseable -->

### Changed
- **Requires pyintellicenter >= 0.1.20** - Bumped the protocol-library pin (manifest + pyproject) and dropped the pyintellicenter mypy skip.

## [3.7.0] - 2026-06-01

### Added
- **System operating mode sensor (Auto / Service / Time out)** - Exposes the IntelliCenter system operating mode that the Pentair app shows as a dashboard banner. IntelliCenter reports it on the SYSTEM object's `SERVICE` attribute; the integration surfaces it as an enum sensor (`auto`/`service`/`timeout`) with per-state labels localized across all 12 supported languages. Requires pyintellicenter >= 0.1.18 (which exports the `SERVICE_ATTR` constant). Only the `AUTO` value is hardware-confirmed; the Service/Timeout protocol strings are inferred from Pentair documentation and normalized case/space-insensitively, with any unexpected value reported as unknown. Thanks to the Home Assistant community member (dbb1) who requested it.
- **Runtime detection of newly-added equipment** (#42) - Equipment added to the Pentair system after Home Assistant has started (for example a second IntelliChem controller coming online) now surfaces its sensors and controls automatically, without requiring a restart. The coordinator watches the pool model for previously-unseen objects and notifies each platform so it can create the matching entities at runtime. Thanks to @bhamiltoncx for the report.
- **Runtime detection now covers dependent equipment** (#57) - Extends the runtime detection above to equipment whose entities depend on another object: a heater added to a body that already has a water heater / climate entity now updates that entity's available modes in place (derived from the live model), and a pump circuit (`PMPCIRC`) that arrives before its parent pump is re-evaluated once the pump appears. Neither requires a restart any more.
- **HCOMBO operation modes** - Water heater entities backed by an HCOMBO heater now expose all four sub-modes as selectable operation modes: Gas Only, Heat Pump Only, Hybrid, and Dual. The last-used operation is remembered and restored on turn-on. Bodies with both an HCOMBO and a standard heater are fully supported. Thanks to @jbonta whose PRs #45 and #46 this work is based on.

### Changed
- **Test/dev environment now tracks released Home Assistant** - Bumped the test stack to Home Assistant 2026.5.4 (Python 3.14.2+, `pytest-homeassistant-custom-component` 0.13.333) to match production. The previous pin (HA 2025.11.3) still shipped the deprecated options-flow `config_entry` setter (warn-only for custom integrations), which silently masked #40 in CI; tracking the shipped HA version ensures such removals are exercised before release.
- **Integration type-checked against current Home Assistant** (#55) - Modernized the integration's type annotations for the Home Assistant 2026.5.x API (`ConfigFlowResult`, `ZeroconfServiceInfo`, fully typed config-flow steps) so it passes `mypy --strict` against the installed Home Assistant, removing a long-standing type-checking escape hatch. Internal only - no functional change.

### Fixed
- **Options flow 500 error** (#40) - Opening the integration options (the gear icon on the integration card) raised *"Config flow could not be loaded: 500 Internal Server Error"*. `OptionsFlowHandler` assigned `self.config_entry` in its `__init__`, but Home Assistant made `config_entry` a read-only property on the base `OptionsFlow` and removed the deprecated setter in 2025.12, so the assignment raised `AttributeError: property 'config_entry' ... has no setter` on current Home Assistant. The handler now relies on the `config_entry` that the base class provides. Thanks to @jeffstearns for the detailed report and traceback.
- **Retry setup on transient connection errors** (#41) - When Home Assistant restarts while IntelliCenter (or its bridge) is briefly unreachable or still booting, setup now raises `ConfigEntryNotReady` so HA retries with exponential backoff instead of leaving the entry in a permanent error state requiring a manual reload. Only connection-level failures are retried; a rejected command or non-network error still fails loudly, and the partially started coordinator is always torn down (no leaked reconnect task). Thanks to @jeffstearns for the report and @merritt925 whose PR #44 this fix is based on.
- **SAm light show missing from effect list** (#47) - The SAm IntelliBrite light show (reported by IntelliCenter as `USE=SAMMOD`) was missing from the effect map, so selecting it from the controller or IntelliCenter web app left the Home Assistant light entity's effect showing null. Added the `SAMMOD` -> "SAm" mapping in pyintellicenter (>=0.1.17). Thanks to @CrewDawg72 for reporting.
- **HCOMBO heater control** - Multi-mode heaters (e.g. Pentair UltraTemp ETi Hybrid, subtype `HCOMBO`) can now be turned on and off correctly. IntelliCenter ignores `HEATER` attribute changes for HCOMBO heaters; the fix routes all control through the body's `MODE` attribute instead. Thanks to @jbonta whose PRs #45 and #46 this work is based on.
- **Pump-circuit setpoints no longer lock in guessed defaults** - A pump circuit (`PMPCIRC`) that briefly appeared before its parent pump caused the number platform to build a speed/flow setpoint with default RPM-only limits; because Home Assistant de-duplicates entities by unique id, that placeholder could never be upgraded to the correct control once the real pump (RPM-only, GPM-only, or dual-mode VSF) arrived in a later update. The number platform now defers entity creation until the parent pump is known (mirroring the select platform), so the runtime re-dispatch builds the correct entity and limits the first time. Follow-up to #57.

---

## [3.6.6] - 2026-03-10

### Added
- **Climate Entity** - Full support for UltraTemp heat pump with cooling
  - `HVACAction.COOLING` detection for active cooling state
  - Preset modes reflecting detected heating/cooling capabilities
  - Simplified HVAC modes (Off/Auto) driven by actual equipment state
- **IntelliChem Dosing Sensors** - Acid and chlorine dosing volume monitoring
- **VSF Pump Control** - Variable Speed/Flow pump mode selection and speed/flow setpoints
  - Unified speed entity for RPM and GPM control
  - Mode selector for VSF pumps supporting both RPM and GPM
- **Pump Speed/Flow Control** - Number entities for variable speed pump setpoints

### Changed
- **pyintellicenter 0.1.15** - Updated protocol library with climate and pump improvements
- Climate entity current state driven by actual heating/cooling action, not mode status
- Improved pump entity creation: removed restrictive subtype checks for PMPCIRC entities

### Fixed
- **Water Heater Operation Mode** - Resolved validation error when setting operation mode; decoupled operation from body STATUS
- **IntelliChem Tank Level** - Corrected off-by-one error in acid tank level reporting (#36)
- Light effect control now works correctly with pyintellicenter 0.1.7+

---

## [3.6.5] - 2026-03-05

### Fixed
- Decoupled water heater operation from body STATUS for independent control (#35)
- Corrected IntelliChem acid tank level off-by-one error (#36)
- Updated `native_value` docstring to document `value_offset` parameter

---

## [3.6.4] - 2026-03-04

### Fixed
- Resolved water heater operation mode validation error when changing heater modes (#33)

---

## [3.6.3] - 2026-02-26

### Changed
- Climate entity preset modes now reflect detected heating/cooling capabilities
- Simplified climate HVAC modes to Off/Auto
- Climate current state properly driven by heating/cooling action instead of mode status
- **pyintellicenter 0.1.15** - Protocol library update

---

## [3.6.2] - 2026-01-21

### Added
- **Climate Entity** - New platform for UltraTemp heat pump cooling support (#24)
- `HVACAction.COOLING` detection for climate entity (#26)

---

## [3.6.1] - 2026-01-21

### Added
- **IntelliChem Dosing Sensors** - Acid and chlorine dosing volume monitoring (#18)
- **VSF Pump Control** - Variable Speed/Flow pump mode selection with unified speed entity (#22)
- **Pump Speed/Flow Control** - Number entities for variable speed pump setpoints (#19, #20)

### Fixed
- Removed restrictive pump subtype checks for PMPCIRC entities (#21)
- License in README corrected to match actual license (#16)

---

## [3.6.0] - 2025-12-22

### Fixed
- Light effect control with pyintellicenter 0.1.7 (#17)
- HACS zip release structure (#14)

### Changed
- **pyintellicenter 0.1.7** - Protocol library update with light effect fixes
- Updated README for HACS default repository status (#15)

---

## [3.5.6] - 2025-11-28

### Changed
- UI improvements for entity display and configuration
- **pyintellicenter 0.1.6** - Protocol library update

---

## [3.5.5] - 2025-11-28

### Fixed
- Entity default values corrected for initial state handling

### Changed
- **pyintellicenter 0.1.5** - Protocol library update

---

## [3.5.4] - 2025-11-27

### Removed
- **Deprecated valve support** - Removed unused valve platform (#10)

---

## [3.5.3] - 2025-11-27

### Changed
- **pyintellicenter 0.1.4** - Protocol library update
- Removed dead code and unused imports

---

## [3.5.2] - 2025-11-27

### Added
- Convenience methods for entity state management
- Config entity support improvements
- Release workflow to attach zip asset to GitHub releases

### Changed
- Code cleanup and organization improvements

---

## [3.5.0] - 2025-11-27

### Added
- **IntelliChem Controls** - pH and ORP setpoint control via Number entities
- **Chemistry Sensors** - pH level, ORP level, calcium hardness, cyanuric acid, total alkalinity
- **Pump Diagnostics** - Power (W), speed (RPM), flow (GPM) sensors with diagnostic entity category
- **Tank Level Sensors** - Acid and chlorine tank level monitoring (diagnostic category)
- **Internationalization** - 12 language translations:
  - English, Spanish, French, German, Italian, Portuguese
  - Chinese (Simplified & Traditional), Japanese, Korean
  - Russian, Dutch

### Changed
- **Home Assistant 2025.11+ Required** - Minimum version updated
- **pyintellicenter 0.1.1** - Updated to stable release of protocol library
- **Documentation Rewrite** - Complete overhaul following joyfulhouse organization standards
- Sensor entity categories reorganized for cleaner UI:
  - Chemistry and pump sensors marked as diagnostic
  - Tank levels moved to diagnostic category
- Translation system updated to use `translation_key` for SelectSelector options
- Improved config flow translations with proper abort messages

### Fixed
- Fixed `reconfigure_successful` translation key not displaying properly
- Fixed firmware version sensor incorrectly having `state_class` attribute

---

## [3.1.0] - 2025-11-25

### Added
- **Protocol Library Extraction** - Separated `pyintellicenter` into standalone PyPI package
  - Published to PyPI: [pyintellicenter](https://pypi.org/project/pyintellicenter/)
  - Enables reuse in other projects
  - Simplifies testing and maintenance
- **Device Classes** - Added appropriate device classes to entities:
  - `SensorDeviceClass.PH` for pH sensors
  - `CoverDeviceClass.SHUTTER` for pool covers
  - `SwitchDeviceClass.SWITCH` for circuits
- **Configuration Options Flow** - User-configurable connection settings:
  - Keepalive interval (30-300 seconds)
  - Reconnect delay (10-120 seconds)
- **PoolConnectionHandler** - Extracted connection management from coordinator
- **Connection Metrics** - Response time tracking and health monitoring

### Changed
- Integration now imports from `pyintellicenter` package instead of embedded modules
- Manifest requires `pyintellicenter>=0.0.5a12`
- Updated code structure for better separation of concerns

---

## [3.0.0] - 2025-11-24

### Added
- **Platinum Quality Scale Achievement** - Full compliance with Home Assistant's highest quality tier
- **Comprehensive Test Suite** - 175+ automated tests covering:
  - Protocol layer (message parsing, flow control, keepalive)
  - Controller layer (connection management, reconnection logic)
  - Model layer (PoolObject, PoolModel state management)
  - All platform entities (light, switch, sensor, binary_sensor, water_heater, cover, number)
  - Config flow and options flow
  - Diagnostics
- **Full Type Annotations** - mypy strict mode compliance
- **Code Documentation** - Comprehensive docstrings throughout
- **Circuit Breaker Pattern** - Prevents hammering dead servers (opens after 5 failures)
- **orjson Integration** - 2-3x faster JSON serialization

### Changed
- Quality scale upgraded from Gold to Platinum
- All code formatted with ruff (replaced black/isort)
- Enhanced error handling and logging

---

## [2.2.1] - 2025-11-20

### Fixed
- **CRITICAL: Keepalive Mechanism** - Replaced broken ping/pong with lightweight queries
  - IntelliCenter doesn't support ping/pong protocol
  - Now sends `{"command":"GetQuery","queryName":"GetHardwareDefinition"}` as keepalive
  - Configurable interval (default 90s) prevents idle disconnections

---

## [2.2.0] - 2025-11-18

### Added
- **Gold Quality Scale Achievement** - Comprehensive automated test suite
- Test coverage for critical integration components
- Enhanced test fixtures with realistic pool equipment data

### Changed
- **Improved Connection Stability**
  - 15-second debounce before marking device disconnected
  - Prevents rapid online/offline transitions
- **Protocol Health Monitoring**
  - Idle timeout: 120s with no data = dead connection
  - Flow control deadlock detection: 45s stuck = reset queue
  - Heartbeat interval: 30s (reduced from 10s)

### Fixed
- Excessive device unavailable notifications during brief network interruptions
- Entities going offline too frequently
- Rapid reconnection attempts

---

## [2.1.0] - 2025-11-15

### Added
- **Silver Quality Scale Achievement**
- Comprehensive troubleshooting documentation
- Diagnostic capabilities

### Changed
- Connection recovery with exponential backoff (30s base, 1.5x multiplier)
- Enhanced documentation

---

## [2.0.0] - 2025-11-10

### Added
- Home Assistant config flow UI setup
- Zeroconf auto-discovery
- Multiple platform support:
  - `light` - Pool/spa lights with color effects
  - `switch` - Circuits, bodies of water, vacation mode
  - `sensor` - Temperature, chemistry, pump metrics
  - `binary_sensor` - Pump status, schedules, freeze protection
  - `water_heater` - Pool/spa heater control
  - `number` - Setpoint controls
  - `cover` - Pool covers

### Changed
- Migrated from black/isort to ruff
- Fixed network connectivity issues
- Added automated test suite

---

## [1.x and Earlier]

This integration builds upon the foundational work of the original IntelliCenter integrations:

- **[@dwradcliffe/intellicenter](https://github.com/dwradcliffe/intellicenter)** - Original implementation that pioneered Home Assistant support for Pentair IntelliCenter
- **[@jlvaillant/intellicenter](https://github.com/jlvaillant/intellicenter)** - Enhanced fork with additional features

See the [Credits](README.md#credits) section of the README for full attributions.

---

## Version Comparison

| Version | Quality Scale | Tests | Key Feature |
|---------|---------------|-------|-------------|
| 3.6.6 | Platinum | 217 | Climate entity, VSF pumps, water heater fixes |
| 3.6.x | Platinum | 217 | Climate, IntelliChem dosing, pump control |
| 3.5.x | Platinum | 175+ | IntelliChem, i18n, valve removal |
| 3.1.0 | Platinum | 175+ | pyintellicenter extraction |
| 3.0.0 | Platinum | 175+ | Full test coverage |
| 2.2.x | Gold | 59 | Connection stability |
| 2.1.0 | Silver | 16 | Documentation |
| 2.0.0 | Bronze | 14 | Config flow |

---

[Unreleased]: https://github.com/joyfulhouse/intellicenter/compare/v3.16.0...HEAD
[3.16.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.15.0...v3.16.0
[3.15.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.14.0...v3.15.0
[3.14.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.13.2...v3.14.0
[3.14.0b1]: https://github.com/joyfulhouse/intellicenter/compare/v3.13.2...v3.14.0b1
[3.13.2]: https://github.com/joyfulhouse/intellicenter/compare/v3.13.1...v3.13.2
[3.13.1]: https://github.com/joyfulhouse/intellicenter/compare/v3.13.0...v3.13.1
[3.13.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.13.0b1...v3.13.0
[3.13.0b1]: https://github.com/joyfulhouse/intellicenter/compare/v3.12.2...v3.13.0b1
[3.12.2]: https://github.com/joyfulhouse/intellicenter/compare/v3.12.1...v3.12.2
[3.12.1]: https://github.com/joyfulhouse/intellicenter/compare/v3.12.0...v3.12.1
[3.12.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.11.1...v3.12.0
[3.12.0b2]: https://github.com/joyfulhouse/intellicenter/compare/v3.12.0b1...v3.12.0b2
[3.12.0b1]: https://github.com/joyfulhouse/intellicenter/compare/v3.11.1...v3.12.0b1
[3.7.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.6.6...v3.7.0
[3.6.6]: https://github.com/joyfulhouse/intellicenter/compare/v3.6.5...v3.6.6
[3.6.5]: https://github.com/joyfulhouse/intellicenter/compare/v3.6.4...v3.6.5
[3.6.4]: https://github.com/joyfulhouse/intellicenter/compare/v3.6.3...v3.6.4
[3.6.3]: https://github.com/joyfulhouse/intellicenter/compare/v3.6.2...v3.6.3
[3.6.2]: https://github.com/joyfulhouse/intellicenter/compare/v3.6.1...v3.6.2
[3.6.1]: https://github.com/joyfulhouse/intellicenter/compare/v3.6.0...v3.6.1
[3.6.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.5.6...v3.6.0
[3.5.6]: https://github.com/joyfulhouse/intellicenter/compare/v3.5.5...v3.5.6
[3.5.5]: https://github.com/joyfulhouse/intellicenter/compare/v3.5.4...v3.5.5
[3.5.4]: https://github.com/joyfulhouse/intellicenter/compare/v3.5.3...v3.5.4
[3.5.3]: https://github.com/joyfulhouse/intellicenter/compare/v3.5.2...v3.5.3
[3.5.2]: https://github.com/joyfulhouse/intellicenter/compare/v3.5.0...v3.5.2
[3.5.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.1.0...v3.5.0
[3.1.0]: https://github.com/joyfulhouse/intellicenter/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/joyfulhouse/intellicenter/compare/v2.2.1...v3.0.0
[2.2.1]: https://github.com/joyfulhouse/intellicenter/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/joyfulhouse/intellicenter/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/joyfulhouse/intellicenter/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/joyfulhouse/intellicenter/releases/tag/v2.0.0
