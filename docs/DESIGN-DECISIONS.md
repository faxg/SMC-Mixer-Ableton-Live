# Design decisions

## ADR-001: Built on Live's `_Framework` (legacy Python remote-script API)

**Status:** Accepted (v1–v21, December 2026). Revisit if Live stops shipping `_Framework`.

### Context

The SMC-Mixer is a Mackie-protocol controller (8 pitch-bend faders, 8 relative knobs, note buttons). Live's built-in **MackieControl** script drives it, but it lacked things we wanted:
- a visible session box showing which tracks the faders cover;
- view-aware navigation;
- auto-arm;
- fader behaviour without LED flicker.

We looked at every way Live lets third parties add control-surface logic:

| Option | Official? | Documented? | Verdict |
|---|---|---|---|
| **MIDI Map** (Ctrl/Cmd+M) | Yes | Yes | Fixed 1:1 mappings only. No box, no logic. |
| **`UserConfiguration.txt`** (`_UserScript`) | Yes | Partly | Basic mixer/transport/device mapping. No box that follows selection, no view-aware arrows, no auto-arm. |
| **Max for Live** (LOM `ControlSurface`, grabbing controls) | Yes | Yes (Live Object Model) | Only active while the device is in the Set, needs Max patching or JS, grab quirks reported, and probably can't draw the session box. |
| **Extensions SDK** (JavaScript, Live 12.4.5+ Suite beta) | Yes (experimental) | Yes | Runs once per right-click trigger. No hardware MIDI input, no persistent control surface. Wrong tool. |
| **Python remote script, `ableton.v3`** | Installing user scripts is supported | No | Ableton's current framework (Move, APC64, Launchkey MK4, Launch Control XL 3). Viable, see below. |
| **Python remote script, `_Framework`** | Installing user scripts is supported | No | Ableton's older framework, still used by the built-in **MackieControl** in Live 12.4.25. **Chosen.** |

Installing third-party scripts into `User Library/Remote Scripts` is officially supported (since Live 10.1.13). The Python API behind them has never been officially documented, for either framework. Every Ableton controller integration is built this way.

### Decision

Write a custom remote script (`SMC_Mixer_Ring`) on **`_Framework`**. Use framework components only where they help, and handle the hardware's MIDI directly in Python everywhere else:

| From `_Framework` | Handled directly in Python |
|---|---|
| `SessionComponent` (the red box) | Fader handling |
| `MixerComponent` | All buttons |
| `DeviceComponent` (blue hand) | Navigation |
| `EncoderElement` (knob mappings) | Timing |

Reasons:
1. **Stability.** `_Framework` is frozen. It no longer evolves, which means its internals rarely change between Live versions. That matters because we run Live betas. Ableton's own MackieControl depends on it, so it is unlikely to disappear without notice.
2. **Direct control.** `_Framework` lets the script own `receive_midi` and the 100 ms `update_display` tick. Almost every custom behaviour below relies on that. In `ableton.v3` the same behaviours would mean overriding or working around built-in components.
3. **Simplicity.** The whole script is one readable file, testable without Live (`tests/stubs/`).

### What this enabled (custom behaviour)

None of this is possible with MackieControl, MIDI Map or `UserConfiguration.txt`:

| Behaviour | How |
|---|---|
| **Visible session box** (8 tracks × 1 scene) that follows the selected track | `SessionComponent` + `set_highlighting_session_component` |
| **One box-follow rule:** a selection inside the box moves nothing; left of it, the track becomes first; right of it, last | `_keep_selection_in_box` |
| **Box always full** (never empty strips at the end of the set), self-correcting when tracks are deleted or groups folded | `_clamp_box`, visible-tracks listener |
| **Mixer not linked to the session**, so scene stepping is instant with no flicker | `_set_offsets` moves both explicitly |
| **Faders without LED flicker:** value-scaling pickup (no jump, nothing sent back), automation recorded via gestures | `_on_fader`, `_scaled_target`, `begin/end_gesture` |
| **Three knob modes:** Track (6 sends + pan + main volume of the selected track), Device (blue hand), Pan | `_apply_knob_mode` |
| **View-aware arrows:** Session = scenes/tracks, Arrangement = tracks (scrolled into view)/locators | `_vertical`, `_horizontal` |
| **Hold-to-repeat** on arrows, accelerating | `_tick_repeat` |
| **« » bank by group:** jump to the previous/next group, else max 8 tracks | `_jump_group` |
| **Exclusive auto-arm** of the selected track, MIDI and audio, with a fallback arm where Live refuses implicit arm; cleaned up on unload | `_auto_arm`, `_release_fallback_arms` |
| **Record into the selected clip slot** (Session) | `_record_into_selected_slot` |
| **Double-press** Play/Stop for scene/all, a workaround for the SMC's Shift sending no MIDI | `_double_press` |
| **Debounced status-bar messages**, LEDs only sent on change | `_tick_status`, `_refresh_leds` |
| **Robustness:** every entry point error-guarded, unknown MIDI logged once | `_safe`, `_log_unknown` |

### Consequences

- **Risk:** a Live update can change internal behaviour. Mitigations:
  - small code;
  - guarded entry points;
  - 52 unit tests;
  - Live's `Log.txt`;
  - **fallback:** pick the built-in **MackieControl** in the same Control Surface slot. The SMC works at once, without the box and extras.
- `_Framework` gets no new features from Ableton. Anything new we write ourselves.
- If Ableton ever removes `_Framework`, port to `ableton.v3` (see Future directions).

---

## Future directions (not decided)

### Option A: Standardize on `ableton.v3` and behave more like Move

`ableton.v3` is Ableton's current framework. It is in Live 12.4.25 under `MIDI Remote Scripts/ableton/v3`, and Move, APC64, Launchkey MK4 and Launch Control XL 3 use it. It ships ready-made components that overlap with much of this script:

| `ableton.v3.control_surface.components` | Covers |
|---|---|
| `session_ring`, `session_ring_selection_linking`, `session_navigation` | The box and how it follows the selection |
| `auto_arm`, `target_track` | Auto-arm, "selected track" targeting |
| `mixer`, `channel_strip`, `send_index_control` | Faders, sends, pan |
| `transport`, `recording`, `view_control`, `scroll` | Transport, record, navigation |
| `device`, `device_navigation`, `device_bank_navigation` | Blue hand / device control |

**Why it's attractive**
- Behaviour consistent with **Move's "Control Live" mode**, which the owner also uses: one mental model for both devices.
- Less hand-written code for the standard parts.
- Being on the framework Ableton actively develops makes it future-proof.

**Costs and risks**
- Equally undocumented, and more abstract: you declare elements, a component map and modes, and the framework wires them up.
- Many of the custom behaviours above would need component overrides, and some (fader catch-up without feedback, double-press, group banking, the box-follow rule) may fight the framework's defaults.
- v3 is still evolving, so internals can shift between Live versions. That matters on betas.
- The test stubs (`tests/stubs/_Framework`) would have to be rewritten for v3.

**Suggested path**
1. Learn v3 on a fresh script first (planned: the M-VAVE SMK-37 Elite, where v3's selected-track targeting and auto-arm fit naturally).
2. Then spike an `SMC_Mixer_Move` variant on a branch: v3 session ring + mixer + transport, with Move-like defaults.
3. Compare it side by side with `SMC_Mixer_Ring` in Live, and keep whichever feels better. Both could also ship, as two entries in the Control Surface list.

### Option B: Max for Live companion

A small M4L device could add on-screen feedback or settings UI on top of the Python script, using the documented Live Object Model. Not needed today.
