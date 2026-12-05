# Changelog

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
