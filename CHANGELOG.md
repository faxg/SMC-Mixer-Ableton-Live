# Changelog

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
