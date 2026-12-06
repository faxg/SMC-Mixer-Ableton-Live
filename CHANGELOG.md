# Changelog

## Docs (2026-12-06): design decisions
- New `docs/DESIGN-DECISIONS.md`: why the script is built on `_Framework` (options compared, what it enabled, risks and fallback), and a possible future direction: `ableton.v3` with Move-like behaviour. Linked from the README.

## v21 (2026-12-06): review, comments, robustness
Fixes:
- The box always covers 8 tracks: « » near the end of the set no longer leaves empty strips (all box moves are clamped to "8 tracks before the end").
- The box corrects itself when tracks are deleted or groups are folded (listener on the visible tracks).
- Deferred callbacks (after selection / scene changes) are error-guarded like everything else.
- Fallback arms (auto-arm on tracks where Live refuses the Push-style arm) are removed when the script unloads.
- Double-press timing uses a monotonic clock (immune to system clock changes).

Simplicity / performance:
- Removed the unused Shift support (the SMC's Shift sends no MIDI).
- The visible track list is cached and refreshed only when it changes, instead of being rebuilt on every fader message.
- Strip buttons use named rows (`ROW_REC` …) instead of arithmetic; named `CONTROL_CHANGE` status; small helpers `_defer` and `_log_unknown`.
- Developer documentation: a module docstring explaining the design, plus comments on the non-obvious parts (value scaling, automation gestures, deferral, unlinked mixer, Exclusive Solo).
- Tests: 52.
- Housekeeping: lint-clean code and tests, the layout generator reads the version from the script, the package entry point is documented.

## v20 (2026-12-06)
- One box-follow rule for every selection (mouse, arrows, SMC buttons). Inside the box, nothing moves (no more screen jumps when clicking Solo/Mute in Live). Left of the box, the track becomes first; right of it, last. This replaces the v9 rule "a mouse click makes the track first".
- Removed the selection-source tracking entirely (and with it the class of stale-marker bugs fixed in v15).
- Tests: 47.

## v19.1 (2026-12-06)
- Session view: Play launches the selected clip and **Play twice** launches the selected scene. Stop stops the selected track's clips and **Stop twice** stops all clips (`DOUBLE_PRESS_SECONDS`). Arrangement view keeps the global transport.
- The SMC's Shift button turned out to send no MIDI. Note 70 (Mackie Shift) is still honoured for other units.
- Unknown button notes and CCs on the SMC port are logged once each.
- « » now also select the track the box lands on, so ◀ ▶ continue from there instead of jumping back to a selection outside the box.
- The knob diagnostic log is only written when `DEBUG_MIDI` is on.
- Tests: 45.

## v16 (2026-12-06)
- Session view: Rec records into the selected clip slot (selected track × selected scene). It arms the track if needed; on a recording slot it stops; on a slot with a clip it toggles Session Record (overdub). Arrangement view keeps Arrangement record. The Rec LED shows the slot / Session Record state.
- Auto-arm includes audio tracks (`AUTO_ARM_AUDIO`). If Live refuses the Push-style arm, the script uses a normal arm and removes it again when the selection moves on. Pressing R makes an arm the user's own.
- Tests: 38 (clip-slot recording, audio auto-arm and fallback).

## v15 (2026-12-05): code review
Fixes:
- Arrangement view: an arrow press at the end of the track list left a stale "arrow" marker, so the next mouse click scrolled minimally instead of making the clicked track first.
- Removed the fragile scene flag; the scene follow-up is now idempotent instead.
- Held buttons stop after ~30 s if a release message gets lost (`REPEAT_MAX_TICKS`).
- LEDs are resent after a port change or replug (`refresh_state` clears the LED cache).
- Each repeated step is error-guarded on its own; teardown removes each listener independently.

Quality:
- One `VERSION` constant; named constants for knob roles (`TRACK_MODE_SENDS`, `PAN_KNOB`, `MAIN_KNOB`) and strip rows.
- One helper for "tracks under the strips" (`_box_tracks`), one for selecting (`_select_track`), one for moving the box (`_set_offsets`).
- Button handling via a dispatch table; fader value scaling as a pure function.
- Added unit tests with Live API stubs (`tests/`).

## v14 (2026-12-05)
- Status bar messages are debounced: nothing is written while you step or hold an arrow; the final scene / track / mode name appears ~250 ms after you stop (`STATUS_DELAY_TICKS`).

## v13 (2026-12-05)
- Session view scene stepping is smoother: the box moves in the same step as the selection (no ~100 ms two-stage redraw).
- The mixer is no longer linked to the session box, so a row change no longer reassigns channel strips or rebuilds the MIDI map. Columns still update the mixer.
- LED refresh builds the track list once per tick instead of once per strip.

## v12 (2026-12-05)
- Back to exclusive, Push-style auto-arm (the arm follows the selection); the non-exclusive v11 variant felt odd in practice.
- Kept from v11: R toggles arm, including switching the auto-arm off on the selected track; « » jump between groups.

## v11 (2026-12-05)
- Auto-arm is non-exclusive: the selected MIDI track gets a normal arm after ~300 ms; other armed tracks stay armed. Leftover Push-style implicit arms are cleared on load.
- R toggles arm freely (un-arming the selected track works; a manual change cancels a pending auto-arm).
- « » jump to the previous / next group track, or 8 tracks when there is no group in that direction.

## v10 (2026-12-05)
- Arrangement view: ▲ ▼ use Live's own view navigation, so the selected track scrolls into view.
- Hold ▲ ▼ ◀ ▶ / Rew / FF for auto-repeat (faster after ~1.5 s).

## v9
- A mouse click on a track makes it the first track in the box. SMC □ selects without moving the box.

## v8
- The box scrolls by one track when the selection leaves it (no page jumps).

## v7
- View-aware arrows: Session ▲▼ scenes / ◀▶ tracks; Arrangement ▲▼ tracks / ◀▶ locators.
- Knob mode moved to "press the lit □ again".

## v6
- Session view: ▲ ▼ step through scenes; the box row follows the selected scene.

## v4–v5
- Knobs on the selected track (Sends A–F, Pan, Main volume), plus Device and Pan modes.
- Faders handled in Python with value-scaling catch-up: no LED flashing, automation via begin/end gesture.
- Auto-arm on select for MIDI tracks.

## v3
- Buttons handled directly (the `_Framework` button elements did not react to the SMC-Mixer). LED feedback.

## v1–v2
- First version: session box, faders, knobs, M/S/R/□, transport.
