# SMC-Mixer Ring  v14  (Live 12.4)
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
#   << >>        box to the previous / next group track (or 8 tracks if none)
#   Rew FF       jump 1 bar back / forward
#   Stop         stop; when already stopped: back to start
#   Play         play                       Rec   Arrangement record on/off
#
# AUTO_ARM: selecting a MIDI track (SMC or mouse) arms it exclusively, the way
# Push does ("armed by selection": the arm moves with the selection). Tracks you
# armed yourself with R stay armed. R on the auto-armed track turns it off.

import Live
from _Framework.ControlSurface import ControlSurface
from _Framework.InputControlElement import MIDI_CC_TYPE
from _Framework.EncoderElement import EncoderElement
from _Framework.SessionComponent import SessionComponent
from _Framework.MixerComponent import MixerComponent
from _Framework.DeviceComponent import DeviceComponent

DEBUG_MIDI = False
NUM_TRACKS = 8
FOLLOW_SELECTION = True
AUTO_ARM = True
KNOB_SENSITIVITY = 2.0
PICKUP_WINDOW = 0.02        # fader counts as "caught" within 2 %
GESTURE_IDLE_TICKS = 4      # ~400 ms without movement ends an automation touch
REPEAT_DELAY_TICKS = 4      # hold ~400 ms before auto-repeat starts (1 tick = ~100 ms)
REPEAT_FAST_TICKS = 15      # after ~1.5 s: 2 steps per tick
STATUS_DELAY_TICKS = 2      # status bar text appears ~200-300 ms after the last step

CH = 0
REC, SOLO, MUTE, SELECT, KNOB_PUSH = 0, 8, 16, 24, 32
KNOB_CC = 16
BANK_LEFT, BANK_RIGHT = 46, 47
REW, FFWD, STOP, PLAY, RECORD = 91, 92, 93, 94, 95
UP, DOWN, LEFT, RIGHT = 96, 97, 98, 99
BUTTON_NOTES = list(range(0, 40)) + [BANK_LEFT, BANK_RIGHT] + list(range(91, 100))
NOTE_ON, NOTE_OFF, PITCH_BEND = 0x90, 0x80, 0xE0
REPEATABLE = (UP, DOWN, LEFT, RIGHT, REW, FFWD)
MODES = ['Track', 'Device', 'Pan']


class SMCMixerRing(ControlSurface):

    def __init__(self, c_instance):
        ControlSurface.__init__(self, c_instance)
        self._knob_mode = 0
        self._led_cache = {}
        self._selection_source = None   # 'arrow' / 'button' / None (= mouse or other)
        self._held = {}                  # repeatable note -> ticks held
        self._scene_from_smc = False
        self._status_text = None          # pending status bar message
        self._status_wait = 0
        self._fader_hw = [None] * NUM_TRACKS          # last hardware position 0..1
        self._gestures = {}                            # strip -> (parameter, idle ticks)
        with self.component_guard():
            self._create_controls()
            self._setup_session_and_mixer()
            self._setup_device()
            self._apply_knob_mode(announce=False)
        self.song().view.add_selected_track_listener(self._on_selected_track)
        self.song().view.add_selected_scene_listener(self._on_selected_scene)
        self.schedule_message(2, self._auto_arm)
        self.schedule_message(2, self._follow_scene)
        self.show_message('SMC-Mixer Ring v14: ready')
        self.log_message('SMC-Mixer Ring v14: loaded')

    # ------------------------------------------------------------ controls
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

    def _setup_session_and_mixer(self):
        self._session = SessionComponent(NUM_TRACKS, 1)
        self._session.name = 'SMC_Session'
        self._mixer = MixerComponent(NUM_TRACKS)
        self._mixer.name = 'SMC_Mixer'
        # mixer is NOT linked to the session: a scene (row) change must not
        # reassign channel strips or rebuild the MIDI map; see _set_offsets
        self.set_highlighting_session_component(self._session)

    def _setup_device(self):
        self._device = DeviceComponent()
        self._device.name = 'SMC_Device'
        self.set_device_component(self._device)

    # ------------------------------------------------------- MIDI routing
    def build_midi_map(self, midi_map_handle):
        ControlSurface.build_midi_map(self, midi_map_handle)
        script = self._c_instance.handle()
        for note in BUTTON_NOTES:
            Live.MidiMap.forward_midi_note(script, midi_map_handle, CH, note)
        for ch in range(NUM_TRACKS):
            Live.MidiMap.forward_midi_pitchbend(script, midi_map_handle, ch)

    def receive_midi(self, midi_bytes):
        if len(midi_bytes) == 3:
            status = midi_bytes[0] & 0xF0
            channel = midi_bytes[0] & 0x0F
            if status in (NOTE_ON, NOTE_OFF):
                if DEBUG_MIDI:
                    self.log_message('SMC-Mixer Ring: note %s' % ' '.join('%02X' % b for b in midi_bytes))
                if channel == CH:
                    note = midi_bytes[1]
                    pressed = status == NOTE_ON and midi_bytes[2] > 0
                    if pressed:
                        if note in REPEATABLE:
                            self._held[note] = 0
                        self._safe(self._on_button, note)
                    else:
                        self._held.pop(note, None)
                return
            if status == PITCH_BEND and channel < NUM_TRACKS:
                value = (midi_bytes[1] | (midi_bytes[2] << 7)) / 16383.0
                self._safe(self._on_fader, channel, value)
                return
        ControlSurface.receive_midi(self, midi_bytes)

    def handle_nonsysex(self, midi_bytes):
        pass

    def _safe(self, func, *args):
        try:
            func(*args)
        except Exception as e:
            self.log_message('SMC-Mixer Ring: error %s' % e)

    # ---------------------------------------------------------- faders
    def _on_fader(self, index, hw):
        track = self._track_at(index)
        previous = self._fader_hw[index]
        self._fader_hw[index] = hw
        if track is None:
            return
        param = track.mixer_device.volume
        span = param.max - param.min
        current = (param.value - param.min) / span if span else 0.0
        if abs(hw - current) <= PICKUP_WINDOW or previous is None:
            target = hw if abs(hw - current) <= PICKUP_WINDOW else current
        elif hw > previous:     # moving up: close the gap proportionally
            target = current + (hw - previous) * (1.0 - current) / max(1e-6, 1.0 - previous)
        elif hw < previous:     # moving down
            target = current - (previous - hw) * current / max(1e-6, previous)
        else:
            target = current
        target = max(0.0, min(1.0, target))
        if abs(target - hw) <= PICKUP_WINDOW:
            target = hw
        if target != current:
            self._touch(index, param)
            param.value = param.min + target * span

    def _touch(self, index, param):
        gesture = self._gestures.get(index)
        if gesture is None or gesture[0] != param:
            if gesture is not None:
                self._release(index)
            try:
                param.begin_gesture()
            except Exception:
                pass
        self._gestures[index] = (param, 0)

    def _release(self, index):
        param, _ = self._gestures.pop(index)
        try:
            param.end_gesture()
        except Exception:
            pass

    def _status(self, text):
        # debounced: only the last message of a quick series is shown
        self._status_text = text
        self._status_wait = STATUS_DELAY_TICKS

    def _tick_status(self):
        if self._status_text is None:
            return
        if self._held:                    # still holding an arrow: keep waiting
            self._status_wait = STATUS_DELAY_TICKS
            return
        self._status_wait -= 1
        if self._status_wait <= 0:
            self.show_message(self._status_text)
            self._status_text = None

    def _tick_repeat(self):
        for note in list(self._held):
            ticks = self._held[note] + 1
            self._held[note] = ticks
            if ticks >= REPEAT_DELAY_TICKS:
                for _ in range(2 if ticks >= REPEAT_FAST_TICKS else 1):
                    self._on_button(note)

    def _tick_gestures(self):
        for index in list(self._gestures):
            param, idle = self._gestures[index]
            if idle >= GESTURE_IDLE_TICKS:
                self._release(index)
            else:
                self._gestures[index] = (param, idle + 1)

    # ----------------------------------------------------------- buttons
    def _track_at(self, index):
        tracks = self._visible_tracks()
        pos = self._session.track_offset() + index
        return tracks[pos] if 0 <= pos < len(tracks) else None

    def _on_button(self, note):
        song = self.song()
        if note < 40:
            group, index = divmod(note, 8)
            track = self._track_at(index)
            if group == 4:
                self._knob_push(index, track)
                return
            if track is None:
                return
            if group == 0:
                self._toggle_arm(track)
            elif group == 1:
                self._toggle_solo(track)
            elif group == 2:
                track.mute = not track.mute
            elif group == 3:
                if track == song.view.selected_track:
                    self._step_knob_mode(1)
                else:
                    self._selection_source = 'button'
                    song.view.selected_track = track
        elif note in (BANK_LEFT, BANK_RIGHT):
            self._jump_group(-1 if note == BANK_LEFT else 1)
        elif note in (UP, DOWN):
            delta = -1 if note == UP else 1
            if self._session_view_visible():
                self._step_scene(delta)
            else:
                self._step_arrangement_track(delta)
        elif note in (LEFT, RIGHT):
            delta = -1 if note == LEFT else 1
            if self._session_view_visible():
                self._step_selection(delta)
            elif delta < 0:
                song.jump_to_prev_cue()
                self._status('SMC: previous locator')
            else:
                song.jump_to_next_cue()
                self._status('SMC: next locator')
        elif note == PLAY:
            song.start_playing()
        elif note == STOP:
            if song.is_playing:
                song.stop_playing()
            else:
                song.current_song_time = 0.0
        elif note == RECORD:
            song.record_mode = not song.record_mode
        elif note in (REW, FFWD):
            bar = song.signature_numerator * 4.0 / song.signature_denominator
            song.jump_by(-bar if note == REW else bar)

    def _session_view_visible(self):
        try:
            return Live.Application.get_application().view.is_view_visible('Session')
        except Exception:
            return False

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
        if 0 <= target < len(tracks) and target in groups:
            self._status('SMC: box at %s' % tracks[target].name)

    def _step_arrangement_track(self, delta):
        before = self.song().view.selected_track
        self._selection_source = 'arrow'
        try:
            nav = Live.Application.Application.View.NavDirection
            Live.Application.get_application().view.scroll_view(
                nav.up if delta < 0 else nav.down, 'Arranger', False)
        except Exception as e:
            self.log_message('SMC-Mixer Ring: scroll_view failed %s' % e)
        after = self.song().view.selected_track
        if after == before:
            self._step_selection(delta)   # fallback: select without scrolling
        else:
            self._status('SMC: %s' % after.name)

    def _step_scene(self, delta):
        scenes = list(self.song().scenes)
        if not scenes:
            return
        current = self.song().view.selected_scene
        index = scenes.index(current) if current in scenes else 0
        index = max(0, min(index + delta, len(scenes) - 1))
        if scenes[index] == current:
            return
        self._scene_from_smc = True
        self.song().view.selected_scene = scenes[index]
        self._set_offsets(self._session.track_offset(), index)   # box moves now, not 100 ms later
        name = scenes[index].name or 'Scene %d' % (index + 1)
        self._status('SMC: %s' % name)

    def _on_selected_scene(self):
        if self._scene_from_smc:          # already handled in _step_scene
            self._scene_from_smc = False
            return
        self.schedule_message(1, self._follow_scene)   # mouse click on a scene

    def _follow_scene(self):
        scenes = list(self.song().scenes)
        current = self.song().view.selected_scene
        if current in scenes:
            self._set_offsets(self._session.track_offset(), scenes.index(current))

    def _step_selection(self, delta):
        tracks = self._visible_tracks()
        if not tracks:
            return
        current = self.song().view.selected_track
        if current in tracks:
            index = max(0, min(tracks.index(current) + delta, len(tracks) - 1))
        else:
            index = 0
        if tracks[index] != current:
            self._selection_source = 'arrow'
            self.song().view.selected_track = tracks[index]
        self._status('SMC: %s' % tracks[index].name)

    def _toggle_arm(self, track):
        if not track.can_be_armed:
            return
        if getattr(track, 'implicit_arm', False) and not track.arm:
            track.implicit_arm = False    # switch the auto-arm off
            return
        track.arm = not track.arm         # explicit arm toggle, others untouched

    def _toggle_solo(self, track):
        new_state = not track.solo
        if new_state and getattr(self.song(), 'exclusive_solo', False):
            for other in list(self.song().tracks) + list(self.song().return_tracks):
                if other != track and other.solo:
                    other.solo = False
        track.solo = new_state

    def _knob_push(self, index, strip_track):
        mode = MODES[self._knob_mode]
        if mode == 'Track':
            track = self.song().view.selected_track
            mixer = track.mixer_device
            if index < min(6, len(mixer.sends)):
                send = mixer.sends[index]
                send.value = send.min
            elif index == 6:
                mixer.panning.value = mixer.panning.default_value
        elif mode == 'Pan' and strip_track is not None:
            pan = strip_track.mixer_device.panning
            pan.value = pan.default_value

    # ----------------------------------------------------------- auto-arm
    def _auto_arm(self):
        if not AUTO_ARM:
            return
        selected = self.song().view.selected_track
        for track in self.song().tracks:
            if not track.can_be_armed:
                continue
            want = track == selected and track.has_midi_input
            try:
                if track.implicit_arm != want:
                    track.implicit_arm = want
            except Exception:
                pass

    # --------------------------------------------------------- knob modes
    def _step_knob_mode(self, delta):
        self._knob_mode = (self._knob_mode + delta) % len(MODES)
        self._apply_knob_mode()

    def _apply_knob_mode(self, announce=True):
        mode = MODES[self._knob_mode]
        with self.component_guard():
            self._device.set_parameter_controls(None)
            selected = self._mixer.selected_strip()
            selected.set_pan_control(None)
            selected.set_send_controls(None)
            self._mixer.master_strip().set_volume_control(None)
            for i in range(NUM_TRACKS):
                strip = self._mixer.channel_strip(i)
                strip.set_pan_control(None)
                strip.set_send_controls(None)
            if mode == 'Track':
                num_sends = min(6, len(self.song().return_tracks))
                selected.set_send_controls(tuple(self._knobs[:num_sends]))
                selected.set_pan_control(self._knobs[6])
                self._mixer.master_strip().set_volume_control(self._knobs[7])
            elif mode == 'Device':
                self._device.set_parameter_controls(tuple(self._knobs))
            else:
                for i in range(NUM_TRACKS):
                    self._mixer.channel_strip(i).set_pan_control(self._knobs[i])
        self.request_rebuild_midi_map()
        if announce:
            labels = {'Track': 'Track (K1-6 sends, K7 pan, K8 Main)',
                      'Device': 'Device (selected device 1-8)',
                      'Pan': 'Pan (8 tracks in the box)'}
            self._status('SMC knobs: %s' % labels[mode])

    # --------------------------------------------------------- navigation
    def _visible_tracks(self):
        return list(self.song().visible_tracks)

    def _set_offsets(self, track_offset, scene_offset):
        track_changed = track_offset != self._session.track_offset()
        if track_changed or scene_offset != self._session.scene_offset():
            self._session.set_offsets(track_offset, scene_offset)
        if track_changed:
            self._mixer.set_track_offset(track_offset)   # only when columns move

    def _set_track_offset(self, offset):
        count = len(self._visible_tracks())
        offset = max(0, min(offset, max(0, count - 1)))
        self._set_offsets(offset, self._session.scene_offset())

    def _on_selected_track(self):
        self.schedule_message(1, self._after_selection)

    def _after_selection(self):
        source = self._selection_source
        self._selection_source = None
        self._auto_arm()
        if not FOLLOW_SELECTION:
            return
        tracks = self._visible_tracks()
        current = self.song().view.selected_track
        if current not in tracks:
            return
        index = tracks.index(current)
        offset = self._session.track_offset()
        if source == 'button':                      # SMC select: box stays put
            return
        if source == 'arrow':                       # SMC arrows: scroll just enough
            if index < offset:
                self._set_track_offset(index)
            elif index >= offset + NUM_TRACKS:
                self._set_track_offset(index - NUM_TRACKS + 1)
        else:                                       # mouse click: track becomes first
            self._set_track_offset(index)

    # --------------------------------------------------------------- LEDs
    def update_display(self):
        ControlSurface.update_display(self)
        self._safe(self._tick_gestures)
        self._safe(self._tick_repeat)
        self._safe(self._tick_status)
        self._safe(self._refresh_leds)

    def _led(self, note, on):
        value = 127 if on else 0
        if self._led_cache.get(note) != value:
            self._led_cache[note] = value
            self._send_midi((NOTE_ON | CH, note, value))

    def _is_armed(self, track):
        if not track or not track.can_be_armed:
            return False
        return track.arm or getattr(track, 'implicit_arm', False)

    def _refresh_leds(self):
        song = self.song()
        selected = song.view.selected_track
        tracks = self._visible_tracks()                 # built once per refresh
        offset = self._session.track_offset()
        for i in range(NUM_TRACKS):
            pos = offset + i
            track = tracks[pos] if pos < len(tracks) else None
            self._led(REC + i, self._is_armed(track))
            self._led(SOLO + i, bool(track and track.solo))
            self._led(MUTE + i, bool(track and track.mute))
            self._led(SELECT + i, bool(track and track == selected))
        self._led(PLAY, song.is_playing)
        self._led(STOP, not song.is_playing)
        self._led(RECORD, song.record_mode)

    # ----------------------------------------------------------- teardown
    def disconnect(self):
        try:
            self.song().view.remove_selected_track_listener(self._on_selected_track)
            self.song().view.remove_selected_scene_listener(self._on_selected_scene)
        except Exception:
            pass
        for index in list(self._gestures):
            self._release(index)
        for note in list(self._led_cache):
            self._send_midi((NOTE_ON | CH, note, 0))
        ControlSurface.disconnect(self)
