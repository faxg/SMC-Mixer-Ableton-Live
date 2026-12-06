# SMC-Mixer Ring  (Live 12.4)
# Control-surface script for the M-VAVE SMC-Mixer in DAW (Mackie) mode.
#
# SMC-Mixer messages (standard Mackie Control, MIDI ch 1):
#   Faders 1-8      pitch bend ch 1-8
#   Knobs 1-8       CC 16-23, relative: 1 = right, 65 = left
#   R / S / M / []  notes 0-7 / 8-15 / 16-23 / 24-31   (knob push 32-39 if sent)
#   << >>           notes 46 / 47
#   Rew FF Stop Play Rec   notes 91 92 93 94 95
#   Up Down Left Right     notes 96 97 98 99
#
# LAYOUT
#   Fader n      volume of track n in the box. No value is sent back to the SMC,
#                so the fader LEDs do not flash; a fader that is out of step
#                catches up smoothly ("value scaling") instead of jumping.
#   Knobs        knob mode (press the lit [] of the selected track again):
#                  TRACK  (default) selected track: K1-K6 = Send A-F, K7 = Pan,
#                         K8 = Main volume
#                  DEVICE selected device, parameters 1-8 (racks: macros 1-8)
#                  PAN    pan of the 8 tracks in the box
#   Knob push    TRACK: K1-6 send off, K7 pan centre · PAN: pan centre
#   R S M []     arm toggle / solo / mute (lit = muted) / select (+ exclusive auto-arm)
#   Session view:      Up Down = previous / next scene (box follows the row)
#                      Left Right = previous / next track
#   Arrangement view:  Up Down = previous / next track
#                      Left Right = previous / next locator
#   [] of the selected (lit) track pressed again = next knob mode
#   << >>        box to the previous / next group track (or 8 tracks if none);
#                selects the track the box lands on
#   Rew FF       jump 1 bar back / forward
#   Session view:      Play = launch the selected clip slot · Play twice = selected scene
#                      Stop = stop the selected track's clips · Stop twice = all clips
#                      (the SMC's Shift button sends no MIDI, so it can't be a modifier)
#   Arrangement view:  Play = play · Stop = stop (when stopped: back to start)
#   Rec          Session view: record into the selected clip slot (arms the
#                track; on a recording slot: stop; on a filled slot: Session
#                Record / overdub) · Arrangement view: Arrangement record
#   Hold arrows / Rew / FF to repeat.
#
# AUTO_ARM: selecting a track (SMC or mouse) arms it exclusively, the way Push
# does ("armed by selection": the arm moves with the selection). Tracks you
# armed yourself with R stay armed. R on the auto-armed track turns it off.
# AUTO_ARM_AUDIO also auto-arms audio tracks (input monitoring switches on!).

import time

import Live
from _Framework.ControlSurface import ControlSurface
from _Framework.InputControlElement import MIDI_CC_TYPE
from _Framework.EncoderElement import EncoderElement
from _Framework.SessionComponent import SessionComponent
from _Framework.MixerComponent import MixerComponent
from _Framework.DeviceComponent import DeviceComponent

VERSION = 'v19.1'

# ---------------------------------------------------------------- settings
DEBUG_MIDI = False          # log incoming button notes and knob targets to Live's Log.txt
FOLLOW_SELECTION = True     # the box follows the selected track
AUTO_ARM = True             # selecting a MIDI track arms it (Push-style)
AUTO_ARM_AUDIO = True       # ...audio tracks too (careful: input monitoring / feedback)
KNOB_SENSITIVITY = 2.0      # higher = fewer knob turns for the full range
PICKUP_WINDOW = 0.02        # a fader counts as "caught" within 2 %
GESTURE_IDLE_TICKS = 4      # ~400 ms without fader movement ends an automation touch
REPEAT_DELAY_TICKS = 4      # hold ~400 ms before auto-repeat starts (1 tick = ~100 ms)
REPEAT_FAST_TICKS = 15      # after ~1.5 s: 2 steps per tick
REPEAT_MAX_TICKS = 300      # safety stop after ~30 s if a release message got lost
STATUS_DELAY_TICKS = 2      # status bar text appears ~200-300 ms after the last step
DOUBLE_PRESS_SECONDS = 0.4  # Play / Stop pressed twice within this time = scene / all

# ------------------------------------------------------- SMC-Mixer (Mackie)
NUM_TRACKS = 8
CH = 0                                       # MIDI channel 1
REC, SOLO, MUTE, SELECT, KNOB_PUSH = 0, 8, 16, 24, 32   # first note of each row
STRIP_NOTES_END = KNOB_PUSH + NUM_TRACKS     # notes below this belong to a strip
KNOB_CC = 16
BANK_LEFT, BANK_RIGHT = 46, 47
REW, FFWD, STOP, PLAY, RECORD = 91, 92, 93, 94, 95
UP, DOWN, LEFT, RIGHT = 96, 97, 98, 99
SHIFT_NOTES = (70,)         # Mackie Shift (the SMC's own Shift sends nothing; kept for other units)
BUTTON_NOTES = (list(range(STRIP_NOTES_END)) + [BANK_LEFT, BANK_RIGHT]
                + [REW, FFWD, STOP, PLAY, RECORD, UP, DOWN, LEFT, RIGHT])
# all notes on the SMC's channel are forwarded so unknown buttons can be logged
# (the SMC port carries no keyboard, so nothing is taken away from instruments)
REPEATABLE = (UP, DOWN, LEFT, RIGHT, REW, FFWD)
NOTE_ON, NOTE_OFF, PITCH_BEND = 0x90, 0x80, 0xE0

# ------------------------------------------------------------- knob modes
TRACK_MODE_SENDS = 6        # K1-K6 = Send A-F of the selected track
PAN_KNOB = 6                # K7 = pan of the selected track
MAIN_KNOB = 7               # K8 = Main volume
MODES = ('Track', 'Device', 'Pan')
MODE_LABELS = {
    'Track': 'Track (K1-6 sends, K7 pan, K8 Main)',
    'Device': 'Device (selected device 1-8)',
    'Pan': 'Pan (8 tracks in the box)',
}

# where a track selection came from (decides how the box follows)
SRC_MOUSE, SRC_ARROW, SRC_BUTTON = None, 'arrow', 'button'


class SMCMixerRing(ControlSurface):

    def __init__(self, c_instance):
        ControlSurface.__init__(self, c_instance)
        self._knob_mode = 0
        self._led_cache = {}
        self._selection_source = SRC_MOUSE
        self._held = {}                         # repeatable note -> ticks held
        self._status_text = None                # pending (debounced) status message
        self._status_wait = 0
        self._fader_hw = [None] * NUM_TRACKS    # last hardware fader position 0..1
        self._gestures = {}                     # strip -> (parameter, idle ticks)
        self._auto_armed = set()                # tracks auto-armed with a normal arm
        self._shift = False
        self._unknown_logged = set()
        self._last_press = {}                   # note -> time of the previous press
        with self.component_guard():
            self._create_controls()
            self._setup_components()
            self._apply_knob_mode(announce=False)
        self.song().view.add_selected_track_listener(self._on_selected_track)
        self.song().view.add_selected_scene_listener(self._on_selected_scene)
        self.schedule_message(2, self._auto_arm)
        self.schedule_message(2, self._follow_scene)
        self.show_message('SMC-Mixer Ring %s: ready' % VERSION)
        self.log_message('SMC-Mixer Ring %s: loaded' % VERSION)

    # ------------------------------------------------------------- setup
    def _create_controls(self):
        self._knobs = []
        for i in range(NUM_TRACKS):
            knob = EncoderElement(MIDI_CC_TYPE, CH, KNOB_CC + i,
                                  Live.MidiMap.MapMode.relative_signed_bit)
            try:
                knob.mapping_sensitivity = KNOB_SENSITIVITY
            except Exception:
                pass
            self._knobs.append(knob)

    def _setup_components(self):
        self._session = SessionComponent(NUM_TRACKS, 1)
        self._session.name = 'SMC_Session'
        self._mixer = MixerComponent(NUM_TRACKS)
        self._mixer.name = 'SMC_Mixer'
        # The mixer is deliberately NOT linked to the session: a scene (row)
        # change must not reassign channel strips or rebuild the MIDI map.
        # _set_offsets keeps both in step when the columns move.
        self.set_highlighting_session_component(self._session)
        self._device = DeviceComponent()
        self._device.name = 'SMC_Device'
        self.set_device_component(self._device)

    # ------------------------------------------------------ MIDI routing
    def build_midi_map(self, midi_map_handle):
        ControlSurface.build_midi_map(self, midi_map_handle)
        script = self._c_instance.handle()
        for note in range(128):
            Live.MidiMap.forward_midi_note(script, midi_map_handle, CH, note)
        for ch in range(NUM_TRACKS):
            Live.MidiMap.forward_midi_pitchbend(script, midi_map_handle, ch)
        for cc in range(128):                   # unknown CCs (knob CCs are mapped)
            if not KNOB_CC <= cc < KNOB_CC + NUM_TRACKS:
                Live.MidiMap.forward_midi_cc(script, midi_map_handle, CH, cc)

    def receive_midi(self, midi_bytes):
        if len(midi_bytes) == 3:
            status, channel = midi_bytes[0] & 0xF0, midi_bytes[0] & 0x0F
            if status in (NOTE_ON, NOTE_OFF):
                self._on_note(channel, midi_bytes[1], status == NOTE_ON and midi_bytes[2] > 0, midi_bytes)
                return
            if status == 0xB0:
                cc = midi_bytes[1]
                if ('cc', cc) not in self._unknown_logged:
                    self._unknown_logged.add(('cc', cc))
                    self.log_message('SMC-Mixer Ring: unmapped CC %d ch %d' % (cc, channel + 1))
                return
            if status == PITCH_BEND and channel < NUM_TRACKS:
                value = (midi_bytes[1] | (midi_bytes[2] << 7)) / 16383.0
                self._safe(self._on_fader, channel, value)
                return
        ControlSurface.receive_midi(self, midi_bytes)

    def handle_nonsysex(self, midi_bytes):
        pass

    def refresh_state(self):
        # Live calls this e.g. after MIDI port changes or a replug:
        # resend every LED instead of trusting the cache.
        ControlSurface.refresh_state(self)
        self._led_cache = {}

    def _on_note(self, channel, note, pressed, midi_bytes):
        if DEBUG_MIDI:
            self.log_message('SMC-Mixer Ring: note %s' % ' '.join('%02X' % b for b in midi_bytes))
        if channel != CH:
            return
        if note in SHIFT_NOTES:
            self._shift = pressed
            return
        if note not in BUTTON_NOTES:
            if pressed and note not in self._unknown_logged:
                self._unknown_logged.add(note)
                self.log_message('SMC-Mixer Ring: unmapped button note %d' % note)
            return
        if not pressed:
            self._held.pop(note, None)
            return
        if note in REPEATABLE:
            self._held[note] = 0
        self._safe(self._on_button, note)

    def _safe(self, func, *args):
        try:
            func(*args)
        except Exception as e:
            self.log_message('SMC-Mixer Ring: error in %s: %s' % (getattr(func, '__name__', func), e))

    # --------------------------------------------------- tracks in the box
    def _visible_tracks(self):
        return list(self.song().visible_tracks)

    def _box_tracks(self, tracks=None):
        """The 8 tracks under the strips (None where the box runs past the end)."""
        tracks = self._visible_tracks() if tracks is None else tracks
        offset = self._session.track_offset()
        return [tracks[offset + i] if offset + i < len(tracks) else None
                for i in range(NUM_TRACKS)]

    def _track_at(self, index):
        return self._box_tracks()[index]

    # ------------------------------------------------------------ faders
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
        """Value scaling: the parameter closes the gap to the fader proportionally."""
        if abs(hw - current) <= PICKUP_WINDOW:
            return hw                                   # caught: follow 1:1
        if previous is None or hw == previous:
            return current                              # no direction known yet
        if hw > previous:
            target = current + (hw - previous) * (1.0 - current) / max(1e-6, 1.0 - previous)
        else:
            target = current - (previous - hw) * current / max(1e-6, previous)
        target = max(0.0, min(1.0, target))
        return hw if abs(target - hw) <= PICKUP_WINDOW else target

    def _touch(self, index, param):
        gesture = self._gestures.get(index)
        if gesture is None or gesture[0] != param:
            if gesture is not None:
                self._release(index)
            self._call(param, 'begin_gesture')
        self._gestures[index] = (param, 0)

    def _release(self, index):
        param, _ = self._gestures.pop(index)
        self._call(param, 'end_gesture')

    @staticmethod
    def _call(obj, method):
        try:
            getattr(obj, method)()
        except Exception:
            pass           # older Live versions / deleted tracks

    # ----------------------------------------------------------- buttons
    def _on_button(self, note):
        if note < STRIP_NOTES_END:
            self._on_strip_button(*divmod(note, NUM_TRACKS))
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
        if row == KNOB_PUSH // NUM_TRACKS:
            self._knob_push(index, track)
        elif track is None:
            return
        elif row == REC // NUM_TRACKS:
            self._toggle_arm(track)
        elif row == SOLO // NUM_TRACKS:
            self._toggle_solo(track)
        elif row == MUTE // NUM_TRACKS:
            track.mute = not track.mute
        elif row == SELECT // NUM_TRACKS:
            if track == self.song().view.selected_track:
                self._step_knob_mode(1)
            else:
                self._select_track(track, SRC_BUTTON)

    def _double_press(self, note):
        now = time.time()
        previous = self._last_press.get(note, 0.0)
        self._last_press[note] = 0.0 if now - previous <= DOUBLE_PRESS_SECONDS else now
        return now - previous <= DOUBLE_PRESS_SECONDS

    def _play(self):
        song = self.song()
        if not self._session_view_visible():
            song.start_playing()
        elif self._double_press(PLAY) or self._shift:
            song.view.selected_scene.fire()
            self._status('SMC: launch scene %s' % (song.view.selected_scene.name or ''))
        else:
            slot = song.view.highlighted_clip_slot
            if slot is not None and slot.has_clip:
                slot.fire()
                self._status('SMC: launch %s' % (slot.clip.name or 'clip'))
            else:
                self._status('SMC: empty slot (Rec records into it)')

    def _stop(self):
        song = self.song()
        if self._session_view_visible():
            if self._double_press(STOP) or self._shift:
                song.stop_all_clips()
                self._status('SMC: stop all clips')
            else:
                track = song.view.selected_track
                if hasattr(track, 'stop_all_clips'):
                    track.stop_all_clips()
                    self._status('SMC: stop %s' % track.name)
        elif song.is_playing:
            song.stop_playing()
        else:
            song.current_song_time = 0.0

    def _record(self):
        if self._session_view_visible():
            self._record_into_selected_slot()
        else:
            self.song().record_mode = not self.song().record_mode

    def _record_into_selected_slot(self):
        song = self.song()
        track = song.view.selected_track
        slot = song.view.highlighted_clip_slot
        if slot is None or not track.can_be_armed:
            self._status('SMC: no recordable clip slot selected')
            return
        if slot.has_clip:
            if slot.clip.is_recording:
                slot.fire()                     # stop recording, clip keeps playing
                self._status('SMC: recording stopped')
            else:
                song.session_record = not song.session_record   # overdub
                self._status('SMC: Session Record %s' % ('on' if song.session_record else 'off'))
            return
        if not self._is_armed(track):
            track.arm = True
        slot.fire()                             # armed + empty slot = record
        self._status('SMC: recording into %s' % track.name)

    def _jump_bar(self, direction):
        song = self.song()
        bar = song.signature_numerator * 4.0 / song.signature_denominator
        song.jump_by(direction * bar)

    def _toggle_arm(self, track):
        if not track.can_be_armed:
            return
        if getattr(track, 'implicit_arm', False) and not track.arm:
            track.implicit_arm = False    # switch the auto-arm off
        else:
            track.arm = not track.arm     # explicit arm toggle, others untouched
        self._auto_armed.discard(track)   # from now on the user owns this arm

    def _toggle_solo(self, track):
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

    # -------------------------------------------------------- navigation
    def _app_view(self):
        return Live.Application.get_application().view

    def _session_view_visible(self):
        try:
            return self._app_view().is_view_visible('Session')
        except Exception:
            return False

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

    def _select_track(self, track, source):
        """Select a track, remembering who asked (only if it really changes)."""
        if track != self.song().view.selected_track:
            self._selection_source = source
            self.song().view.selected_track = track

    def _step_track(self, delta):
        tracks = self._visible_tracks()
        if not tracks:
            return
        current = self.song().view.selected_track
        index = tracks.index(current) + delta if current in tracks else 0
        target = tracks[max(0, min(index, len(tracks) - 1))]
        self._select_track(target, SRC_ARROW)
        self._status('SMC: %s' % target.name)

    def _step_arrangement_track(self, delta):
        before = self.song().view.selected_track
        try:
            nav = Live.Application.Application.View.NavDirection
            self._selection_source = SRC_ARROW
            self._app_view().scroll_view(nav.up if delta < 0 else nav.down, 'Arranger', False)
        except Exception as e:
            self.log_message('SMC-Mixer Ring: scroll_view failed: %s' % e)
        after = self.song().view.selected_track
        if after != before:
            self._status('SMC: %s' % after.name)
        else:
            self._selection_source = SRC_MOUSE     # nothing changed: don't leave it set
            self._step_track(delta)                # fallback: select without scrolling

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
        # move the box right away (no ~100 ms two-step redraw); the scene
        # listener's follow-up then finds nothing left to do
        self._set_offsets(self._session.track_offset(), index)
        self._status('SMC: %s' % (scenes[index].name or 'Scene %d' % (index + 1)))

    def _jump_group(self, direction):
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
        # select the track the box landed on, so Left/Right continue from here
        # instead of jumping back to a selection outside the box
        landed = self._box_tracks(tracks)[0]
        if landed is not None:
            self._select_track(landed, SRC_BUTTON)
            self._status('SMC: %s' % landed.name)

    # ---------------------------------------------------------- the box
    def _set_offsets(self, track_offset, scene_offset):
        """Single place that moves the box; idempotent (no change = no work)."""
        track_changed = track_offset != self._session.track_offset()
        if track_changed or scene_offset != self._session.scene_offset():
            self._session.set_offsets(track_offset, scene_offset)
        if track_changed:
            self._mixer.set_track_offset(track_offset)

    def _set_track_offset(self, offset):
        count = len(self._visible_tracks())
        offset = max(0, min(offset, max(0, count - 1)))
        self._set_offsets(offset, self._session.scene_offset())

    def _on_selected_scene(self):
        self.schedule_message(1, self._follow_scene)

    def _follow_scene(self):
        scenes = list(self.song().scenes)
        current = self.song().view.selected_scene
        if current in scenes:
            self._set_offsets(self._session.track_offset(), scenes.index(current))

    def _on_selected_track(self):
        self.schedule_message(1, self._after_selection)

    def _after_selection(self):
        source, self._selection_source = self._selection_source, SRC_MOUSE
        self._auto_arm()
        self._log_knobs()
        if not FOLLOW_SELECTION or source == SRC_BUTTON:   # SMC []: box stays put
            return
        tracks = self._visible_tracks()
        current = self.song().view.selected_track
        if current not in tracks:
            return                                  # e.g. a return or the Main track
        index = tracks.index(current)
        offset = self._session.track_offset()
        if source == SRC_ARROW:                     # scroll just enough
            if index < offset:
                self._set_track_offset(index)
            elif index >= offset + NUM_TRACKS:
                self._set_track_offset(index - NUM_TRACKS + 1)
        else:                                       # mouse: clicked track becomes first
            self._set_track_offset(index)

    def _wants_auto_arm(self, track):
        return track.can_be_armed and (track.has_midi_input or AUTO_ARM_AUDIO)

    def _auto_arm(self):
        if not AUTO_ARM:
            return
        selected = self.song().view.selected_track
        # undo our own normal-arm fallbacks on tracks we left
        for track in list(self._auto_armed):
            if track != selected:
                self._auto_armed.discard(track)
                try:
                    track.arm = False
                except Exception:
                    pass
        for track in self.song().tracks:
            if not track.can_be_armed:
                continue
            want = track == selected and self._wants_auto_arm(track)
            try:
                if track.implicit_arm != want:
                    track.implicit_arm = want
            except Exception:
                pass
        # Live may refuse the Push-style arm (e.g. on audio tracks): fall back
        # to a normal arm that we remove again when the selection moves on
        if selected in list(self.song().tracks) and self._wants_auto_arm(selected) \
                and not self._is_armed(selected) and selected not in self._auto_armed:
            selected.arm = True
            self._auto_armed.add(selected)

    # -------------------------------------------------------- knob modes
    def _step_knob_mode(self, delta):
        self._knob_mode = (self._knob_mode + delta) % len(MODES)
        self._apply_knob_mode()

    def _apply_knob_mode(self, announce=True):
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
        # one line per mode change / selection change, for diagnosing knob targets
        if not DEBUG_MIDI:
            return
        track = self.song().view.selected_track
        self.log_message('SMC-Mixer Ring: knobs=%s selected=%s sends=%d' % (
            MODES[self._knob_mode], getattr(track, 'name', '?'),
            len(getattr(track.mixer_device, 'sends', [])) if track else 0))

    # --------------------------------------------------- periodic (~100 ms)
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
            if ticks > REPEAT_MAX_TICKS:            # lost release message: stop
                del self._held[note]
                continue
            self._held[note] = ticks
            if ticks >= REPEAT_DELAY_TICKS:
                for _ in range(2 if ticks >= REPEAT_FAST_TICKS else 1):
                    self._safe(self._on_button, note)

    def _status(self, text):
        """Debounced status bar message: only the last of a quick series is shown."""
        self._status_text = text
        self._status_wait = STATUS_DELAY_TICKS

    def _tick_status(self):
        if self._status_text is None:
            return
        if self._held:                              # still holding a button: wait
            self._status_wait = STATUS_DELAY_TICKS
            return
        self._status_wait -= 1
        if self._status_wait <= 0:
            self.show_message(self._status_text)
            self._status_text = None

    # -------------------------------------------------------------- LEDs
    def _led(self, note, on):
        value = 127 if on else 0
        if self._led_cache.get(note) != value:
            self._led_cache[note] = value
            self._send_midi((NOTE_ON | CH, note, value))

    def _record_led(self, song):
        if not self._session_view_visible():
            return song.record_mode
        slot = song.view.highlighted_clip_slot
        recording = bool(slot is not None and slot.has_clip and slot.clip.is_recording)
        return recording or song.session_record

    @staticmethod
    def _is_armed(track):
        return bool(track and track.can_be_armed
                    and (track.arm or getattr(track, 'implicit_arm', False)))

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

    # ---------------------------------------------------------- teardown
    def disconnect(self):
        view = self.song().view
        for remove, listener in ((view.remove_selected_track_listener, self._on_selected_track),
                                 (view.remove_selected_scene_listener, self._on_selected_scene)):
            try:
                remove(listener)
            except Exception:
                pass
        for index in list(self._gestures):
            self._release(index)
        for note in list(self._led_cache):
            self._send_midi((NOTE_ON | CH, note, 0))
        ControlSurface.disconnect(self)
