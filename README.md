# SMC-Mixer Ring: M-VAVE SMC-Mixer control surface for Ableton Live 12

An unofficial Ableton Live control-surface script for the **M-VAVE SMC-Mixer** (8 faders, 8 knobs, M/S/R/□ per channel, transport, arrows).

Live's built-in **MackieControl** script works with the SMC-Mixer, but it was written for Mackie desks with scribble-strip displays. With the SMC-Mixer you can't see which tracks the faders control. This script fixes that and adds a workflow built for a display-less controller:

- **Visible session box** around the 8 tracks under the faders. It only scrolls when the selected track leaves it, and always covers 8 tracks.
- **Knobs work on the selected track:** Sends A–F, Pan, Main volume. Or switch to **Device** mode (selected device, parameters 1–8) or **Pan** mode.
- **View-aware arrows:** scenes and tracks in Session view, tracks and locators in Arrangement view. Hold for fast repeat.
- **No flashing fader LEDs:** faders catch up smoothly (value scaling) instead of blinking until picked up. Fader moves still write automation.
- **Auto-arm on select** for MIDI and audio tracks, like Push: the arm moves with the selection. Tracks you armed with R stay armed, and R on the auto-armed track turns it off.
- **« » jump between group tracks**, which suits templates built from groups.
- **Session view clip control:** Play launches the selected clip (twice = scene), Stop stops the track (twice = all clips), and Rec records into the selected slot.
- Button LEDs follow Live (mute, solo, arm, select, play, record).

![SMC-Mixer layout in Live](docs/layout.png)

## Requirements
- Ableton Live 12 (developed and tested on Live 12.4 beta, Windows 11). It uses Live's legacy `_Framework`, which Live 12 still ships.
- M-VAVE SMC-Mixer in **DAW mode** (the factory Mackie Control mode), connected by USB. Turn Bluetooth off at the desk.

## Install
1. Download or clone this repository.
2. Copy the folder **`SMC_Mixer_Ring`** into your User Library's `Remote Scripts` folder:
   - Windows: `Documents\Ableton\User Library\Remote Scripts\`
   - macOS: `~/Music/Ableton/User Library/Remote Scripts/`
   - **Check where your User Library really is:** Live → Settings → Library → *Location of User Library*. If your Documents folder syncs with OneDrive, it's usually `C:\Users\<you>\OneDrive\Documents\Ableton\User Library`. Create `Remote Scripts` if it doesn't exist.
3. Restart Live.
4. **Settings → Tempo & MIDI** (called *Link, Tempo & MIDI* in older versions):
   - Control Surface: **SMC_Mixer_Ring**, Input and Output: **SMC-Mixer**. Windows may show the SMC as two ports, *SMC-Mixer* and *SMC-Mixer (Port 2)*. If one doesn't react, use the other; on the development unit it's *Port 2*.
   - MIDI Ports → both SMC-Mixer inputs: **Track off**, **Remote on**. Both outputs: **Remote on** (button LEDs).
5. Live's status bar shows `SMC-Mixer Ring v21: ready`, and a coloured box appears in Session view.

## Layout

| Control | Function |
|---|---|
| **Fader 1–8** | Volume of track 1–8 in the box. Out-of-step faders catch up smoothly; nothing is sent back, so the fader LEDs stay calm. |
| **Knobs: Track mode** (default) | Selected track: K1–K6 = Send A–F, K7 = Pan, K8 = Main volume |
| **Knobs: Device mode** | Selected device, parameters 1–8 (racks: Macros 1–8; plug-ins: the first 8 *Configured* parameters) |
| **Knobs: Pan mode** | Pan of the 8 tracks in the box |
| **Knob push** (if your unit sends it) | Track mode: K1–6 send off, K7 pan centre · Pan mode: pan centre |
| **M / S / R** | Mute (lit = muted) · Solo (respects Exclusive Solo) · Arm toggle (R on the auto-armed track turns the auto-arm off) |
| **□** | Select track (box stays put). Press the **lit □ again** = next knob mode (Track → Device → Pan) |
| **▲ ▼** | Session: previous / next scene · Arrangement: previous / next track (scrolls into view) |
| **◀ ▶** | Session: previous / next track · Arrangement: previous / next locator |
| **« »** | Move the box to the previous / next group track (if there is none in that direction, 8 tracks) and select the track it lands on |
| **Rew / FF** | Jump 1 bar back / forward |
| **Play** | Session view: launch the selected clip · **twice quickly** = launch the selected scene · Arrangement view: play |
| **Stop** | Session view: stop the selected track's clips · **twice quickly** = stop all clips · Arrangement view: stop (when stopped: back to the start) |
| **Rec** | Session view: record into the selected clip slot (arms the track if needed) · on a recording slot: stop recording · on a slot with a clip: Session Record (overdub) on/off · Arrangement view: Arrangement record on/off |

Hold ▲ ▼ ◀ ▶ / Rew / FF to repeat: it starts after ~0.4 s, then gets faster after ~1.5 s.

**Box behaviour** (one rule for mouse clicks, arrows and SMC buttons):
- If the selected track is already inside the box, the box stays where it is, for example when you click a Solo button in Live.
- If it is left of the box, it becomes the first track in the box. If it is right of the box, it becomes the last.
- The box always covers 8 tracks (if the set has that many). After you delete tracks or fold a group, it corrects itself.
- « » jump to the next group and select it.
- In Session view the box row follows the selected scene.

## Settings
At the top of `SMC_Mixer_Ring/SMCMixerRing.py`:

| Setting | Default | Meaning |
|---|---|---|
| `AUTO_ARM` | `True` | Selecting a track arms it exclusively ("armed by selection", like Push) |
| `AUTO_ARM_AUDIO` | `True` | Include audio tracks. Arming switches input monitoring on, so watch for feedback with mics. |
| `FOLLOW_SELECTION` | `True` | The box follows the selected track |
| `KNOB_SENSITIVITY` | `2.0` | Higher = fewer knob turns for full range |
| `PICKUP_WINDOW` | `0.02` | How close (0–1) a fader must be to count as caught |
| `GESTURE_IDLE_TICKS` | `4` | How long a fader must rest (×~100 ms) before its automation "touch" ends |
| `REPEAT_DELAY_TICKS` / `REPEAT_FAST_TICKS` | `4` / `15` | Hold-to-repeat timing (1 tick ≈ 100 ms) |
| `REPEAT_MAX_TICKS` | `300` | Safety stop for a held button whose release message got lost (~30 s) |
| `STATUS_DELAY_TICKS` | `2` | Status bar text appears this many ticks (×~100 ms) after the last step |
| `DOUBLE_PRESS_SECONDS` | `0.4` | Window for Play / Stop double-press |
| `DEBUG_MIDI` | `False` | Log incoming button messages and knob targets to Live's `Log.txt` |

Restart Live after editing.

## SMC-Mixer MIDI (DAW mode)
These are standard Mackie Control messages on MIDI channel 1, cross-checked with [Mixxx's SMC-Mixer mapping](https://github.com/mixxxdj/mixxx/tree/main/res/controllers).

| Control | Message |
|---|---|
| Faders 1–8 | Pitch bend, channels 1–8 |
| Knobs 1–8 | CC 16–23, relative (1 = right, 65 = left) |
| R / S / M / □ 1–8 | Notes 0–7 / 8–15 / 16–23 / 24–31 |
| « » | Notes 46 / 47 |
| Rew FF Stop Play Rec | Notes 91 92 93 94 95 |
| ▲ ▼ ◀ ▶ | Notes 96 97 98 99 |
| Shift, BT | Nothing: they only work inside the device (Shift for device functions, BT switches Bluetooth) |

## Troubleshooting
- **Script not in the Control Surface list:** it's in the wrong `Remote Scripts` folder. Check *Location of User Library* (OneDrive!), then restart Live.
- **Box visible, but nothing reacts:** In/Out not set to SMC-Mixer, the SMC is in CC/User mode, or Bluetooth and USB are both connected.
- **Buttons play notes on a track:** In: SMC-Mixer has *Track* on. Turn it off.
- **A change to the script has no effect:** Live only loads scripts at startup. Quit Live completely and restart; the status bar shows the loaded version.
- **Something else:** set `DEBUG_MIDI = True`, restart Live, press the buttons, and look for `SMC-Mixer Ring` in `Log.txt` (Windows: `%APPDATA%\Ableton\Live <version>\Preferences\Log.txt`). Every Live version, betas included, has its own folder, so pick the newest one.

## Development

### Why `_Framework`?
The script uses Ableton's older, undocumented `_Framework` Python API on purpose. It is frozen, so it changes little between Live versions, and the built-in MackieControl still depends on it. It also gives the script direct control over MIDI and timing, which most of the custom behaviour needs. The options considered (MIDI Map, `UserConfiguration.txt`, Max for Live, the Extensions SDK, `ableton.v3`), the full list of behaviours this enabled, and the possible future move to `ableton.v3` with Move-like behaviour are in [docs/DESIGN-DECISIONS.md](docs/DESIGN-DECISIONS.md).

### How the code is organised
Everything is in `SMC_Mixer_Ring/SMCMixerRing.py`. The module docstring at the top explains the design; in short:

| Part | How it works |
|---|---|
| **The box** | A `SessionComponent` (8 tracks × 1 scene) is the single source of truth for "which tracks are under the faders". It only moves through `_set_offsets`, which also keeps the mixer strips in step. The mixer is deliberately *not* linked to the session, because that made scene stepping lag. |
| **Knobs** | Real Live MIDI mappings (`EncoderElement`), re-mapped per knob mode in `_apply_knob_mode`. |
| **Faders** | Handled in Python (`_on_fader`) with value scaling (`_scaled_target`). Nothing is sent back, and automation is recorded through `begin_gesture` / `end_gesture`. |
| **Buttons** | Handled in Python (`_on_button`, a dispatch table), because `_Framework` button elements didn't react to the SMC. |
| **Periodic work** | Live's ~100 ms `update_display` tick drives LEDs (only changes are sent), hold-to-repeat, debounced status messages and the end of fader gestures. |
| **Selection** | Listeners on selected track / scene / visible tracks. Live forbids changes inside its notifications, so reactions are deferred (`_defer`). |
| **Robustness** | Every entry point runs through `_safe` (logs instead of raising). Unknown messages are logged once. LEDs are resent after port changes (`refresh_state`). Temporary arms are removed on unload. |

### Tests
Unit tests run without Live, against small stand-ins for Live's API in `tests/stubs/`:
```
python tests/test_smc_mixer_ring.py
```
There are 52 tests. They cover buttons, knob modes, box navigation and its edge cases (Session and Arrangement), group banking, fader value scaling and automation gestures, hold-to-repeat, double-press, clip-slot recording, auto-arm (including the audio fallback), status debouncing, LEDs, track-list changes and teardown. Regression tests were checked to fail on the version that had the bug. They test the script's logic, not Live itself, so always try changes in Live too.

### Layout card
`docs/layout.png` is drawn by `docs/make_layout.py` (then `rsvg-convert -w 1600 docs/layout.svg -o docs/layout.png`).

### Workflow
Edit → run the tests → copy `SMC_Mixer_Ring` into the `Remote Scripts` folder → restart Live → check the version in the status bar → update `CHANGELOG.md`.

## Good to know
- The SMC-Mixer's **Shift button sends no MIDI** in DAW mode (it only works inside the device), so the script can't use it as a modifier. That's why Play and Stop use a double-press instead.
- Unknown buttons and CCs are written to Live's `Log.txt` once each, which helps with other firmware versions.
- Each Live version (including betas) has its own Preferences folder, and with it its own `Log.txt`.

## Notes
- This is an unofficial script, not affiliated with M-VAVE or Ableton. It uses Live's undocumented Python remote-script API (`_Framework`), which can change between Live versions. If it ever stops loading, select the built-in **MackieControl** instead (see [design decisions](docs/DESIGN-DECISIONS.md)).
- Developed with Claude (Anthropic) for a home-studio setup.

## License
MIT. See [LICENSE](LICENSE).
