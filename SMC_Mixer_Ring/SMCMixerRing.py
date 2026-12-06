"""SMC-Mixer Ring: Ableton Live 12 control surface for the M-VAVE SMC-Mixer.

The SMC-Mixer (in its factory "DAW" mode) speaks the Mackie Control protocol.
Live's own MackieControl script works with it, but it was written for desks
with displays, so on the SMC you can't see which tracks the faders control.
This script draws Live's coloured "session box" around those 8 tracks and
adds a workflow built for a display-less controller. The full user-facing
layout is in README.md; this file explains *how* it works.

Overview of the design
----------------------
* The box (`SessionComponent`, 8 tracks x 1 scene) is the single source of
  truth for "which 8 tracks are under the faders". It only ever moves through
  `_set_offsets`, which also keeps the mixer strips (used by Pan mode) in step.
* Knobs are real Live MIDI mappings (`EncoderElement`), so Live handles them
  natively and fast. Which parameters they hit depends on the knob mode.
* Faders and buttons are handled in Python (`receive_midi`):
    - buttons, because `_Framework` button elements didn't react to the SMC;
    - faders, so nothing is sent back to the SMC (its fader LEDs would blink
      until picked up) and so out-of-step faders can catch up smoothly.
* Everything that has to happen "later" or "regularly" runs on Live's ~100 ms
  `update_display` tick: LEDs, hold-to-repeat, debounced status messages and
  the end of fader automation gestures.
* Live forbids changing the song from inside its own notifications, so
  reactions to selection changes are deferred with `schedule_message`.

SMC-Mixer messages (Mackie Control, MIDI channel 1)
---------------------------------------------------
  Faders 1-8          pitch bend on channels 1-8
  Knobs 1-8           CC 16-23, relative (1 = right, 65 = left)
  R / S / M / [] 1-8  notes 0-7 / 8-15 / 16-23 / 24-31  (knob push 32-39, if sent)
  << >>               notes 46 / 47
  Rew FF Stop Play Rec   notes 91-95
  Up Down Left Right     notes 96-99
  Shift               nothing: it only works inside the device
"""

import time

import Live
from _Framework.ControlSurface import ControlSurface
from _Framework.InputControlElement import MIDI_CC_TYPE
from _Framework.EncoderElement import EncoderElement
from _Framework.SessionComponent import SessionComponent
from _Framework.MixerComponent import MixerComponent
from _Framework.DeviceComponent import DeviceComponent

VERSION = 'v21'

# ---------------------------------------------------------------- settings
# Safe to edit; restart Live afterwards. 1 tick = one update_display call (~100 ms).
DEBUG_MIDI = False          # log incoming button notes and knob targets to Live's Log.txt
FOLLOW_SELECTION = True     # the box follows the selected track
AUTO_ARM = True             # selecting a track arms it, Push-style
AUTO_ARM_AUDIO = True       # ...audio tracks too (careful: input monitoring / feedback)
KNOB_SENSITIVITY = 2.0      # higher = fewer knob turns for the full range
PICKUP_WINDOW = 0.02        # a fader counts as "caught" within 2 % of the value
GESTURE_IDLE_TICKS = 4      # fader still for ~400 ms = end of an automation "touch"
REPEAT_DELAY_TICKS = 4      # hold ~400 ms before auto-repeat starts
REPEAT_FAST_TICKS = 15      # after ~1.5 s: 2 steps per tick
REPEAT_MAX_TICKS = 300      # safety stop after ~30 s, in case a release message got lost
STATUS_DELAY_TICKS = 2      # status bar text appears ~200-300 ms after the last step
DOUBLE_PRESS_SECONDS = 0.4  # Play / Stop pressed twice within this time = scene / all clips

# ------------------------------------------------------- SMC-Mixer (Mackie)
NUM_TRACKS = 8
CH = 0                                       # MIDI channel 1 (0-based)
NOTE_ON, NOTE_OFF, CONTROL_CHANGE, PITCH_BEND = 0x90, 0x80, 0xB0, 0xE0

# Each strip button row is a block of 8 notes: note = row * 8 + strip index.
ROW_REC, ROW_SOLO, ROW_MUTE, ROW_SELECT, ROW_KNOB_PUSH = range(5)
REC, SOLO, MUTE, SELECT, KNOB_PUSH = (row * NUM_TRACKS for row in
                                     (ROW_REC, ROW_SOLO, ROW_MUTE, ROW_SELECT, ROW_KNOB_PUSH))
STRIP_NOTES_END = KNOB_PUSH + NUM_TRACKS     # notes below this belong to a strip

KNOB_CC = 16                                 # knobs send CC 16-23
BANK_LEFT, BANK_RIGHT = 46, 47
REW, FFWD, STOP, PLAY, RECORD = 91, 92, 93, 94, 95
UP, DOWN, LEFT, RIGHT = 96, 97, 98, 99
BUTTON_NOTES = frozenset(list(range(STRIP_NOTES_END))
                         + [BANK_LEFT, BANK_RIGHT, REW, FFWD, STOP, PLAY, RECORD,
                            UP, DOWN, LEFT, RIGHT])
REPEATABLE = (UP, DOWN, LEFT, RIGHT, REW, FFWD)   # hold to repeat

# ------------------------------------------------------------- knob modes
TRACK_MODE_SENDS = 6        # Track mode: K1-K6 = Send A-F of the selected track
PAN_KNOB = 6                # Track mode: K7 = pan of the selected track
MAIN_KNOB = 7               # Track mode: K8 = Main volume (the SMC has no master fader)
MODES = ('Track', 'Device', 'Pan')
MODE_LABELS = {
    'Track': 'Track (K1-6 sends, K7 pan, K8 Main)',
    'Device': 'Device (selected device 1-8)',
    'Pan': 'Pan (8 tracks in the box)',
}


class SMCMixerRing(ControlSurface):

    def __init__(self, c_instance):
        ControlSurface.__init__(self, c_instance)
        self._knob_mode = 0                     # index into MODES
        self._tracks = None                     # cached song.visible_tracks (see _visible_tracks)
        self._led_cache = {}                    # note -> last value sent, to avoid MIDI spam
        self._held = {}                         # repeatable note -> ticks held
        self._status_text = None                # pending (debounced) status bar message
        self._status_wait = 0
        self._fader_hw = [None] * NUM_TRACKS    # last hardware fader position, 0..1
        self._gestures = {}                     # strip index -> (parameter, idle ticks)
        self._auto_armed = set()                # tracks we armed with a *normal* arm (fallback)
        self._unknown_logged = set()            # unknown notes / CCs already logged once
        self._last_press = {}                   # note -> time of the previous press
        with self.component_guard():
            self._create_knobs()
            self._setup_components()
            self._apply_knob_mode(announce=False)
        song = self.song()
        song.view.add_selected_track_listener(self._on_selected_track)
        song.view.add_selected_scene_listener(self._on_selected_scene)
        song.add_visible_tracks_listener(self._on_visible_tracks)
        self._defer(self._auto_arm)
        self._defer(self._follow_scene)
        self.show_message('SMC-Mixer Ring %s: ready' % VERSION)
        self.log_message('SMC-Mixer Ring %s: loaded' % VERSION)

    # ================================================================ setup
    def _create_knobs(self):
        # Relative "signed bit" encoders: 1..63 = right, 65..127 = left.
        self._knobs = []
        for i in range(NUM_TRACKS):
            knob = EncoderElement(MIDI_CC_TYPE, CH, KNOB_CC + i,
                                  Live.MidiMap.MapMode.relative_signed_bit)
            try:
                knob.mapping_sensitivity = KNOB_SENSITIVITY
            except Exception:
                pass                            # not available in every Live version
            self._knobs.append(knob)

    def _setup_components(self):
        self._session = SessionComponent(NUM_TRACKS, 1)
        self._session.name = 'SMC_Session'
        # The mixer is deliberately NOT linked to the session (no set_mixer):
        # linked, every scene (row) change reassigns all channel strips and
        # rebuilds the MIDI map, which made scene stepping lag and flicker.
        # _set_offsets moves both when the columns change.
        self._mixer = MixerComponent(NUM_TRACKS)
        self._mixer.name = 'SMC_Mixer'
        self.set_highlighting_session_component(self._session)   # draws the box
        self._device = DeviceComponent()
        self._device.name = 'SMC_Device'
        self.set_device_component(self._device)                  # the "blue hand"

    # ========================================================= MIDI routing
    def build_midi_map(self, midi_map_handle):
        # Live only delivers messages to receive_midi that we explicitly
        # forward here. The knobs are mapped by _Framework (super call).
        ControlSurface.build_midi_map(self, midi_map_handle)
        script = self._c_instance.handle()
        # All notes on the SMC's port: buttons, plus logging of unknown ones.
        # Safe because no keyboard plays through this port.
        for note in range(128):
            Live.MidiMap.forward_midi_note(script, midi_map_handle, CH, note)
        for ch in range(NUM_TRACKS):            # faders
            Live.MidiMap.forward_midi_pitchbend(script, midi_map_handle, ch)
        for cc in range(128):                   # only to log unknown CCs
            if not KNOB_CC <= cc < KNOB_CC + NUM_TRACKS:
                Live.MidiMap.forward_midi_cc(script, midi_map_handle, CH, cc)

    def receive_midi(self, midi_bytes):
        if len(midi_bytes) == 3:
            status, channel = midi_bytes[0] & 0xF0, midi_bytes[0] & 0x0F
            if status in (NOTE_ON, NOTE_OFF):
                pressed = status == NOTE_ON and midi_bytes[2] > 0   # note-on vel 0 = release
                self._on_note(channel, midi_bytes[1], pressed, midi_bytes)
                return
            if status == CONTROL_CHANGE:
                self._log_unknown(('cc', midi_bytes[1]),
                                  'unmapped CC %d ch %d' % (midi_bytes[1], channel + 1))
                return
            if status == PITCH_BEND and channel < NUM_TRACKS:
                value = (midi_bytes[1] | (midi_bytes[2] << 7)) / 16383.0   # 14-bit -> 0..1
                self._safe(self._on_fader, channel, value)
                return
        ControlSurface.receive_midi(self, midi_bytes)

    def handle_nonsysex(self, midi_bytes):
        pass    # _Framework's default logs every message it doesn't know; we handle them

    def refresh_state(self):
        # Live calls this after MIDI port changes or a replug: the SMC's LEDs
        # are then in an unknown state, so forget the cache and resend all.
        ControlSurface.refresh_state(self)
        self._led_cache = {}

    def _on_note(self, channel, note, pressed, midi_bytes):
        if DEBUG_MIDI:
            self.log_message('SMC-Mixer Ring: note %s' % ' '.join('%02X' % b for b in midi_bytes))
        if channel != CH:
            return
        if note not in BUTTON_NOTES:
            if pressed:
                self._log_unknown(note, 'unmapped button note %d' % note)
            return
        if not pressed:
            self._held.pop(note, None)          # release ends hold-to-repeat
            return
        if note in REPEATABLE:
            self._held[note] = 0
        self._safe(self._on_button, note)

    # ============================================================ helpers
    def _safe(self, func, *args):
        """Run func; log instead of raising, so one bad call can't break the script."""
        try:
            func(*args)
        except Exception as e:
            self.log_message('SMC-Mixer Ring: error in %s: %s' % (getattr(func, '__name__', func), e))

    def _defer(self, func):
        """Run func on the next tick: Live forbids changes inside its notifications."""
        self.schedule_message(1, lambda: self._safe(func))

    def _log_unknown(self, key, text):
        if key not in self._unknown_logged:
            self._unknown_logged.add(key)
            self.log_message('SMC-Mixer Ring: %s' % text)

    @staticmethod
    def _call(obj, method):
        try:
            getattr(obj, method)()
        except Exception:
            pass        # older Live versions, deleted tracks

    def _session_view_visible(self):
        try:
            return self._app_view().is_view_visible('Session')
        except Exception:
            return False

    @staticmethod
    def _app_view():
        return Live.Application.get_application().view

    # ===================================================== tracks in the box
    def _visible_tracks(self):
        # Cached because faders ask for it on every message; the listener on
        # song.visible_tracks (adding, deleting, folding) clears the cache.
        if self._tracks is None:
            self._tracks = list(self.song().visible_tracks)
        return self._tracks

    def _on_visible_tracks(self):
        self._tracks = None
        self._defer(self._clamp_box)

    def _box_tracks(self):
        """The 8 tracks under the strips (None where the box runs past the end)."""
        tracks = self._visible_tracks()
        offset = self._session.track_offset()
        return [tracks[offset + i] if offset + i < len(tracks) else None
                for i in range(NUM_TRACKS)]

    def _track_at(self, index):
        return self._box_tracks()[index]

    # =============================================================== the box
    def _set_offsets(self, track_offset, scene_offset):
        """The only place that moves the box. Idempotent: no change, no work."""
        track_changed = track_offset != self._session.track_offset()
        if track_changed or scene_offset != self._session.scene_offset():
            self._session.set_offsets(track_offset, scene_offset)
        if track_changed:
            self._mixer.set_track_offset(track_offset)

    def _set_track_offset(self, offset):
        # Keep the box full: never start it later than 8 tracks before the end.
        last_start = max(0, len(self._visible_tracks()) - NUM_TRACKS)
        self._set_offsets(max(0, min(offset, last_start)), self._session.scene_offset())

    def _clamp_box(self):
        self._set_track_offset(self._session.track_offset())

    def _on_selected_track(self):
        self._defer(self._after_selection)

    def _after_selection(self):
        self._auto_arm()
        self._log_knobs()
        if FOLLOW_SELECTION:
            self._keep_selection_in_box()

    def _keep_selection_in_box(self):
        """One rule for every selection (mouse, arrows, SMC buttons):
        inside the box -> the box stays put; left of it -> the track becomes
        the first in the box; right of it -> the last in the box."""
        tracks = self._visible_tracks()
        current = self.song().view.selected_track
        if current not in tracks:
            return                              # a return track or Main: not in the box
        index = tracks.index(current)
        offset = self._session.track_offset()
        if index < offset:
            self._set_track_offset(index)
        elif index >= offset + NUM_TRACKS:
            self._set_track_offset(index - NUM_TRACKS + 1)

    def _on_selected_scene(self):
        self._defer(self._follow_scene)

    def _follow_scene(self):
        scenes = list(self.song().scenes)
        current = self.song().view.selected_scene
        if current in scenes:
            self._set_offsets(self._session.track_offset(), scenes.index(current))

    # ============================================================== faders
    def _on_fader(self, index, hw):
        previous = self._fader_hw[index]
        self._fader_hw[index] = hw
        track = self._track_at(index)
        if track is None:
            return
        param = track.mixer_device.volume
        span = param.max - param.min
        if not span:
            return
        current = (param.value - param.min) / span
        target = self._scaled_target(current, hw, previous)
        if target != current:
            self._touch(index, param)
            param.value = param.min + target * span

    @staticmethod
    def _scaled_target(current, hw, previous):
        """Value scaling, like Live's "Value Scaling" takeover mode.

        Out of step, the parameter moves in the fader's direction by the share
        of the remaining distance that the fader just travelled, so both reach
        the end together and the value never jumps. Once within PICKUP_WINDOW
        it follows 1:1. The very first message only teaches us where the fader
        is (previous is None): without a direction we can't scale yet.
        """
        if abs(hw - current) <= PICKUP_WINDOW:
            return hw
        if previous is None or hw == previous:
            return current
        if hw > previous:
            target = current + (hw - previous) * (1.0 - current) / max(1e-6, 1.0 - previous)
        else:
            target = current - (previous - hw) * current / max(1e-6, previous)
        target = max(0.0, min(1.0, target))
        return hw if abs(target - hw) <= PICKUP_WINDOW else target

    # Automation: changes made from a script only record as automation inside
    # a "gesture" (like touching a fader with the mouse). A gesture starts on the
    # first change and ends after GESTURE_IDLE_TICKS without movement.
    def _touch(self, index, param):
        gesture = self._gestures.get(index)
        if gesture is None or gesture[0] != param:
            if gesture is not None:
                self._release(index)            # strip now points at another track
            self._call(param, 'begin_gesture')
        self._gestures[index] = (param, 0)

    def _release(self, index):
        param, _ = self._gestures.pop(index)
        self._call(param, 'end_gesture')

    # ============================================================= buttons
    def _on_button(self, note):
        if note < STRIP_NOTES_END:
            row, index = divmod(note, NUM_TRACKS)
            self._on_strip_button(row, index)
            return
        action = {
            BANK_LEFT: lambda: self._jump_group(-1),
            BANK_RIGHT: lambda: self._jump_group(1),
            UP: lambda: self._vertical(-1),
            DOWN: lambda: self._vertical(1),
            LEFT: lambda: self._horizontal(-1),
            RIGHT: lambda: self._horizontal(1),
            PLAY: self._play,
            STOP: self._stop,
            RECORD: self._record,
            REW: lambda: self._jump_bar(-1),
            FFWD: lambda: self._jump_bar(1),
        }.get(note)
        if action is not None:
            action()

    def _on_strip_button(self, row, index):
        track = self._track_at(index)
        if row == ROW_KNOB_PUSH:
            self._knob_push(index, track)       # Track mode doesn't need a strip track
            return
        if track is None:
            return                              # strip past the end of the set
        if row == ROW_REC:
            self._toggle_arm(track)
        elif row == ROW_SOLO:
            self._toggle_solo(track)
        elif row == ROW_MUTE:
            track.mute = not track.mute
        elif row == ROW_SELECT:
            if track == self.song().view.selected_track:
                self._step_knob_mode(1)         # the lit [] again = next knob mode
            else:
                self._select_track(track)

    def _toggle_arm(self, track):
        if not track.can_be_armed:
            return
        if getattr(track, 'implicit_arm', False) and not track.arm:
            track.implicit_arm = False          # switch the auto-arm off
        else:
            track.arm = not track.arm           # normal toggle, other tracks untouched
        self._auto_armed.discard(track)         # from now on the user owns this arm

    def _toggle_solo(self, track):
        # Setting .solo from a script ignores Live's "Exclusive Solo" preference,
        # so we apply it ourselves.
        song = self.song()
        new_state = not track.solo
        if new_state and getattr(song, 'exclusive_solo', False):
            for other in list(song.tracks) + list(song.return_tracks):
                if other != track and other.solo:
                    other.solo = False
        track.solo = new_state

    def _knob_push(self, index, strip_track):
        mode = MODES[self._knob_mode]
        if mode == 'Track':
            mixer = self.song().view.selected_track.mixer_device
            if index < min(TRACK_MODE_SENDS, len(mixer.sends)):
                send = mixer.sends[index]
                send.value = send.min
            elif index == PAN_KNOB:
                mixer.panning.value = mixer.panning.default_value
        elif mode == 'Pan' and strip_track is not None:
            pan = strip_track.mixer_device.panning
            pan.value = pan.default_value

    def _double_press(self, note):
        """True on the second press within DOUBLE_PRESS_SECONDS (a third press counts as a first)."""
        now = time.monotonic()
        is_double = now - self._last_press.get(note, -1e9) <= DOUBLE_PRESS_SECONDS
        self._last_press[note] = -1e9 if is_double else now
        return is_double

    # ----------------------------------------------------------- transport
    def _play(self):
        song = self.song()
        if not self._session_view_visible():
            song.start_playing()
        elif self._double_press(PLAY):
            song.view.selected_scene.fire()
            self._status('SMC: launch scene %s' % (song.view.selected_scene.name or ''))
        else:
            slot = song.view.highlighted_clip_slot
            if slot is not None and slot.has_clip:
                slot.fire()
                self._status('SMC: launch %s' % (slot.clip.name or 'clip'))
            else:
                # firing an empty slot would start a recording on an armed track
                self._status('SMC: empty slot (Rec records into it)')

    def _stop(self):
        song = self.song()
        if not self._session_view_visible():
            if song.is_playing:
                song.stop_playing()
            else:
                song.current_song_time = 0.0    # second Stop: back to the start
        elif self._double_press(STOP):
            song.stop_all_clips()
            self._status('SMC: stop all clips')
        else:
            track = song.view.selected_track
            if hasattr(track, 'stop_all_clips'):
                track.stop_all_clips()
                self._status('SMC: stop %s' % track.name)

    def _record(self):
        if self._session_view_visible():
            self._record_into_selected_slot()
        else:
            self.song().record_mode = not self.song().record_mode

    def _record_into_selected_slot(self):
        song = self.song()
        track = song.view.selected_track
        slot = song.view.highlighted_clip_slot   # selected track x selected scene
        if slot is None or not track.can_be_armed:
            self._status('SMC: no recordable clip slot selected')
            return
        if slot.has_clip:
            if slot.clip.is_recording:
                slot.fire()                     # stop recording; the clip keeps playing
                self._status('SMC: recording stopped')
            else:
                song.session_record = not song.session_record   # overdub into the clip
                self._status('SMC: Session Record %s' % ('on' if song.session_record else 'off'))
            return
        if not self._is_armed(track):
            track.arm = True
        slot.fire()                             # armed track + empty slot = record
        self._status('SMC: recording into %s' % track.name)

    def _jump_bar(self, direction):
        song = self.song()
        beats_per_bar = song.signature_numerator * 4.0 / song.signature_denominator
        song.jump_by(direction * beats_per_bar)

    # ---------------------------------------------------------- navigation
    def _vertical(self, delta):
        if self._session_view_visible():
            self._step_scene(delta)
        else:
            self._step_arrangement_track(delta)

    def _horizontal(self, delta):
        if self._session_view_visible():
            self._step_track(delta)
        else:
            self._jump_locator(delta)

    def _select_track(self, track):
        # The box follows via the selection listener (_keep_selection_in_box).
        if track != self.song().view.selected_track:
            self.song().view.selected_track = track

    def _step_track(self, delta):
        tracks = self._visible_tracks()
        if not tracks:
            return
        current = self.song().view.selected_track
        index = tracks.index(current) + delta if current in tracks else 0
        target = tracks[max(0, min(index, len(tracks) - 1))]
        self._select_track(target)
        self._status('SMC: %s' % target.name)

    def _step_arrangement_track(self, delta):
        # scroll_view moves the selection like the keyboard arrows do and
        # scrolls the Arrangement; setting selected_track directly doesn't scroll.
        before = self.song().view.selected_track
        try:
            nav = Live.Application.Application.View.NavDirection
            self._app_view().scroll_view(nav.up if delta < 0 else nav.down, 'Arranger', False)
        except Exception as e:
            self.log_message('SMC-Mixer Ring: scroll_view failed: %s' % e)
        after = self.song().view.selected_track
        if after != before:
            self._status('SMC: %s' % after.name)
        else:
            self._step_track(delta)             # fallback: select without scrolling

    def _jump_locator(self, delta):
        song = self.song()
        if delta < 0:
            song.jump_to_prev_cue()
            self._status('SMC: previous locator')
        else:
            song.jump_to_next_cue()
            self._status('SMC: next locator')

    def _step_scene(self, delta):
        scenes = list(self.song().scenes)
        if not scenes:
            return
        current = self.song().view.selected_scene
        index = scenes.index(current) + delta if current in scenes else 0
        index = max(0, min(index, len(scenes) - 1))
        if scenes[index] == current:
            return
        self.song().view.selected_scene = scenes[index]
        # Move the box now rather than in the deferred listener (~100 ms later),
        # which drew every step twice; the listener then finds nothing to do.
        self._set_offsets(self._session.track_offset(), index)
        self._status('SMC: %s' % (scenes[index].name or 'Scene %d' % (index + 1)))

    def _jump_group(self, direction):
        """Move the box to the next / previous group track (8 tracks if there is
        none) and select the track it lands on, so Left / Right continue there."""
        tracks = self._visible_tracks()
        offset = self._session.track_offset()
        groups = [i for i, t in enumerate(tracks) if getattr(t, 'is_foldable', False)]
        if direction > 0:
            ahead = [i for i in groups if i > offset]
            target = ahead[0] if ahead else offset + NUM_TRACKS
        else:
            behind = [i for i in groups if i < offset]
            target = behind[-1] if behind else offset - NUM_TRACKS
        self._set_track_offset(target)
        landed = self._box_tracks()[0]
        if landed is not None:
            self._select_track(landed)
            self._status('SMC: %s' % landed.name)

    # ============================================================ auto-arm
    # Push-style "armed by selection": Live's track.implicit_arm follows the
    # selection and leaves the user's own (explicit) arms alone. Where Live
    # refuses implicit_arm, we fall back to a normal arm and remember it in
    # _auto_armed, so we can take it back when the selection moves on.
    def _wants_auto_arm(self, track):
        return track.can_be_armed and (track.has_midi_input or AUTO_ARM_AUDIO)

    def _auto_arm(self):
        if not AUTO_ARM:
            return
        song = self.song()
        selected = song.view.selected_track
        self._release_fallback_arms(keep=selected)
        for track in song.tracks:
            if track.can_be_armed:
                want = track == selected and self._wants_auto_arm(track)
                try:
                    if track.implicit_arm != want:
                        track.implicit_arm = want
                except Exception:
                    pass
        if (selected in list(song.tracks) and self._wants_auto_arm(selected)
                and not self._is_armed(selected) and selected not in self._auto_armed):
            selected.arm = True
            self._auto_armed.add(selected)

    def _release_fallback_arms(self, keep=None):
        for track in list(self._auto_armed):
            if track != keep:
                self._auto_armed.discard(track)
                try:
                    track.arm = False
                except Exception:
                    pass                        # track was deleted

    @staticmethod
    def _is_armed(track):
        return bool(track and track.can_be_armed
                    and (track.arm or getattr(track, 'implicit_arm', False)))

    # ========================================================== knob modes
    def _step_knob_mode(self, delta):
        self._knob_mode = (self._knob_mode + delta) % len(MODES)
        self._apply_knob_mode()

    def _apply_knob_mode(self, announce=True):
        # Unmap all knobs first, then map them for the new mode. The selected
        # strip follows Live's selected track on its own (_Framework).
        mode = MODES[self._knob_mode]
        selected = self._mixer.selected_strip()
        master = self._mixer.master_strip()
        strips = [self._mixer.channel_strip(i) for i in range(NUM_TRACKS)]
        with self.component_guard():
            self._device.set_parameter_controls(None)
            master.set_volume_control(None)
            for strip in [selected] + strips:
                strip.set_pan_control(None)
                strip.set_send_controls(None)
            if mode == 'Track':
                num_sends = min(TRACK_MODE_SENDS, len(self.song().return_tracks))
                selected.set_send_controls(tuple(self._knobs[:num_sends]))
                selected.set_pan_control(self._knobs[PAN_KNOB])
                master.set_volume_control(self._knobs[MAIN_KNOB])
            elif mode == 'Device':
                self._device.set_parameter_controls(tuple(self._knobs))
            else:
                for strip, knob in zip(strips, self._knobs):
                    strip.set_pan_control(knob)
        self.request_rebuild_midi_map()
        self._log_knobs()
        if announce:
            self._status('SMC knobs: %s' % MODE_LABELS[mode])

    def _log_knobs(self):
        if not DEBUG_MIDI:
            return
        track = self.song().view.selected_track
        self.log_message('SMC-Mixer Ring: knobs=%s selected=%s sends=%d' % (
            MODES[self._knob_mode], getattr(track, 'name', '?'),
            len(getattr(track.mixer_device, 'sends', [])) if track else 0))

    # ===================================================== periodic (~100 ms)
    def update_display(self):
        ControlSurface.update_display(self)
        self._safe(self._tick_gestures)
        self._safe(self._tick_repeat)
        self._safe(self._tick_status)
        self._safe(self._refresh_leds)

    def _tick_gestures(self):
        for index in list(self._gestures):
            param, idle = self._gestures[index]
            if idle >= GESTURE_IDLE_TICKS:
                self._release(index)
            else:
                self._gestures[index] = (param, idle + 1)

    def _tick_repeat(self):
        for note in list(self._held):
            ticks = self._held[note] + 1
            if ticks > REPEAT_MAX_TICKS:
                del self._held[note]            # release message lost: stop repeating
                continue
            self._held[note] = ticks
            if ticks >= REPEAT_DELAY_TICKS:
                for _ in range(2 if ticks >= REPEAT_FAST_TICKS else 1):
                    self._safe(self._on_button, note)

    def _status(self, text):
        """Debounced status bar message: only the last one of a quick series shows."""
        self._status_text = text
        self._status_wait = STATUS_DELAY_TICKS

    def _tick_status(self):
        if self._status_text is None:
            return
        if self._held:                          # still holding a button: keep waiting
            self._status_wait = STATUS_DELAY_TICKS
            return
        self._status_wait -= 1
        if self._status_wait <= 0:
            self.show_message(self._status_text)
            self._status_text = None

    # ================================================================ LEDs
    def _led(self, note, on):
        value = 127 if on else 0
        if self._led_cache.get(note) != value:  # only send changes
            self._led_cache[note] = value
            self._send_midi((NOTE_ON | CH, note, value))

    def _refresh_leds(self):
        song = self.song()
        selected = song.view.selected_track
        for i, track in enumerate(self._box_tracks()):
            self._led(REC + i, self._is_armed(track))
            self._led(SOLO + i, bool(track and track.solo))
            self._led(MUTE + i, bool(track and track.mute))
            self._led(SELECT + i, bool(track and track == selected))
        self._led(PLAY, song.is_playing)
        self._led(STOP, not song.is_playing)
        self._led(RECORD, self._record_led(song))

    def _record_led(self, song):
        if not self._session_view_visible():
            return song.record_mode
        slot = song.view.highlighted_clip_slot
        recording = bool(slot is not None and slot.has_clip and slot.clip.is_recording)
        return recording or song.session_record

    # ============================================================ teardown
    def disconnect(self):
        song = self.song()
        for remove, listener in ((song.view.remove_selected_track_listener, self._on_selected_track),
                                 (song.view.remove_selected_scene_listener, self._on_selected_scene),
                                 (song.remove_visible_tracks_listener, self._on_visible_tracks)):
            try:
                remove(listener)
            except Exception:
                pass
        self._release_fallback_arms()           # don't leave our temporary arms behind
        for index in list(self._gestures):
            self._release(index)
        for note in list(self._led_cache):      # all SMC LEDs off
            self._send_midi((NOTE_ON | CH, note, 0))
        ControlSurface.disconnect(self)
