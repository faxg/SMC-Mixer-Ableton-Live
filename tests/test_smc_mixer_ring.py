"""Unit tests for SMC_Mixer_Ring, run against small stand-ins for Live's API.

    python tests/test_smc_mixer_ring.py

They check the script's own logic (buttons, box, faders, repeat, LEDs); they
cannot prove behaviour inside Live itself.
"""
import importlib
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'stubs'))
sys.path.insert(0, os.path.dirname(HERE))

import Live                                                   # noqa: E402
from _Framework.ControlSurface import ControlSurface          # noqa: E402
# The package's __init__ re-exports the class under the module's name, so load
# the module explicitly to reach its constants (M.UP, M.VERSION, ...).
M = importlib.import_module('SMC_Mixer_Ring.SMCMixerRing')    # noqa: E402
SMCMixerRing = M.SMCMixerRing


# ------------------------------------------------------------- fake song
class Param:
    def __init__(self, value=0.0, lo=0.0, hi=1.0, default=0.0):
        self.value, self.min, self.max, self.default_value = value, lo, hi, default
        self.gestures = []

    def begin_gesture(self):
        self.gestures.append('begin')

    def end_gesture(self):
        self.gestures.append('end')


class MixerDevice:
    def __init__(self, num_sends):
        self.volume = Param(0.85)
        self.panning = Param(0.3, -1.0, 1.0, 0.0)
        self.sends = [Param(0.5) for _ in range(num_sends)]


class Clip:
    def __init__(self, recording=False):
        self.is_recording = recording
        self.name = 'clip'


class ClipSlot:
    def __init__(self, track):
        self.track = track
        self.clip = None
        self.fired = 0

    @property
    def has_clip(self):
        return self.clip is not None

    def fire(self):
        self.fired += 1
        if self.clip is None and self.track._armed():
            self.clip = Clip(recording=True)      # armed + empty = start recording
        elif self.clip is not None and self.clip.is_recording:
            self.clip.is_recording = False        # stop recording


class Track:
    def __init__(self, name, midi=True, group=False, num_sends=6, implicit_ok=True):
        self.name = name
        self.is_foldable = group
        self.can_be_armed = not group
        self.has_midi_input = midi and not group
        self.arm = False
        self.solo = False
        self.mute = False
        self.mixer_device = MixerDevice(num_sends)
        self.clip_slots = [ClipSlot(self) for _ in range(9)]
        self._implicit_ok = implicit_ok           # False: Live refuses Push-style arm
        self._implicit = False

    @property
    def implicit_arm(self):
        return self._implicit

    @implicit_arm.setter
    def implicit_arm(self, value):
        if self._implicit_ok:
            self._implicit = value

    def _armed(self):
        return self.arm or self._implicit

    def stop_all_clips(self):
        self.stopped = getattr(self, 'stopped', 0) + 1


class Scene:
    def __init__(self, name):
        self.name = name
        self.fired = 0

    def fire(self):
        self.fired += 1


class View:
    def __init__(self, song):
        self._song = song
        self._track = song.tracks[0]
        self._scene = song.scenes[0]
        self.track_listeners = []
        self.scene_listeners = []

    @property
    def selected_track(self):
        return self._track

    @selected_track.setter
    def selected_track(self, track):
        self._track = track
        for listener in list(self.track_listeners):
            listener()

    @property
    def selected_scene(self):
        return self._scene

    @selected_scene.setter
    def selected_scene(self, scene):
        self._scene = scene
        for listener in list(self.scene_listeners):
            listener()

    @property
    def highlighted_clip_slot(self):
        if not self._track.can_be_armed and self._track.is_foldable:
            return None
        return self._track.clip_slots[self._song.scenes.index(self._scene)]

    def add_selected_track_listener(self, f):
        self.track_listeners.append(f)

    def remove_selected_track_listener(self, f):
        self.track_listeners.remove(f)

    def add_selected_scene_listener(self, f):
        self.scene_listeners.append(f)

    def remove_selected_scene_listener(self, f):
        self.scene_listeners.remove(f)


class Song:
    def __init__(self):
        names = ['SECTIONS', 'DRUMS', 'KICK', 'PERC', 'BASS', 'BASSLINE', 'MUSIC',
                 'CHORDS', 'MELODY', 'PAD', 'VOX', 'VOICE', 'FX', 'TEXTURE', 'RESAMPLE']
        groups = {'DRUMS', 'BASS', 'MUSIC', 'VOX', 'FX'}
        audio = {'PAD', 'VOICE', 'TEXTURE', 'RESAMPLE'}
        self.tracks = [Track(n, midi=n not in audio, group=n in groups,
                             implicit_ok=n != 'VOICE') for n in names]
        self.visible_tracks = list(self.tracks)
        self.return_tracks = [Track('Return %s' % c, midi=False) for c in 'ABCDEF']
        self.scenes = [Scene('Scene %d' % i) for i in range(1, 10)]
        self.view = View(self)
        self.is_playing = False
        self.record_mode = False
        self.current_song_time = 16.0
        self.signature_numerator, self.signature_denominator = 4, 4
        self.jumps = []
        self.cue_jumps = []
        self.exclusive_solo = False
        self.session_record = False
        self.visible_tracks_listeners = []

    def add_visible_tracks_listener(self, f):
        self.visible_tracks_listeners.append(f)

    def remove_visible_tracks_listener(self, f):
        self.visible_tracks_listeners.remove(f)

    def set_visible(self, tracks):
        self.visible_tracks = tracks
        for listener in list(self.visible_tracks_listeners):
            listener()

    def start_playing(self):
        self.is_playing = True

    def stop_playing(self):
        self.is_playing = False

    def jump_by(self, beats):
        self.jumps.append(beats)

    def stop_all_clips(self):
        self.all_stopped = getattr(self, 'all_stopped', 0) + 1

    def jump_to_prev_cue(self):
        self.cue_jumps.append(-1)

    def jump_to_next_cue(self):
        self.cue_jumps.append(1)


class CInstance:
    def handle(self):
        return 'script'


# ------------------------------------------------------------------ tests
class RingTest(unittest.TestCase):

    def setUp(self):
        self.song = Song()
        ControlSurface.current_song = self.song
        self.app_view = Live.Application.get_application().view
        self.app_view.visible = 'Session'
        self.app_view.on_scroll = None
        self.ring = SMCMixerRing(CInstance())
        self.flush()

    # helpers
    def flush(self):
        while self.ring.scheduled:
            self.ring.scheduled.pop(0)()

    def press(self, note):
        self.ring.receive_midi((0x90, note, 127))
        self.flush()

    def release(self, note):
        self.ring.receive_midi((0x90, note, 0))

    def tap(self, note):
        self.press(note)
        self.release(note)

    def tick(self, n=1):
        for _ in range(n):
            self.ring.update_display()
            self.flush()

    def fader(self, index, value):
        raw = int(round(value * 16383))
        self.ring.receive_midi((0xE0 | index, raw & 0x7F, raw >> 7))

    def offset(self):
        return self.ring._session.track_offset()

    def select(self, name):
        """Mouse click on a track."""
        self.song.view.selected_track = next(t for t in self.song.tracks if t.name == name)
        self.flush()

    def track(self, name):
        return next(t for t in self.song.tracks if t.name == name)

    # --- loading
    def test_loads_and_draws_box(self):
        self.assertIs(self.ring.highlight, self.ring._session)
        self.assertIn('SMC-Mixer Ring %s: ready' % M.VERSION, self.ring.messages)
        self.assertEqual(self.ring.logs[-1], 'SMC-Mixer Ring %s: loaded' % M.VERSION)

    # --- strip buttons
    def test_mute_solo_arm_toggle_track_in_box(self):
        kick = self.track('KICK')                       # strip 3 (index 2)
        self.tap(M.MUTE + 2)
        self.tap(M.SOLO + 2)
        self.tap(M.REC + 2)
        self.assertTrue(kick.mute and kick.solo and kick.arm)
        self.tap(M.REC + 2)
        self.assertFalse(kick.arm)

    def test_r_switches_auto_arm_off(self):
        self.select('CHORDS')
        chords = self.track('CHORDS')
        self.assertTrue(chords.implicit_arm)
        strip = self.ring._box_tracks().index(chords)
        self.tap(M.REC + strip)
        self.assertFalse(chords.implicit_arm or chords.arm)

    def test_auto_arm_is_exclusive(self):
        self.select('CHORDS')
        self.select('MELODY')
        self.assertFalse(self.track('CHORDS').implicit_arm)
        self.assertTrue(self.track('MELODY').implicit_arm)

    def test_auto_arm_audio_tracks(self):
        self.select('PAD')                              # audio, Push-style arm accepted
        self.assertTrue(self.track('PAD').implicit_arm)
        self.assertFalse(self.track('MELODY').implicit_arm)

    def test_auto_arm_audio_fallback_is_removed_when_leaving(self):
        voice = self.track('VOICE')                     # Live refuses implicit arm here
        self.select('VOICE')
        self.assertTrue(voice.arm)                      # normal-arm fallback
        self.select('CHORDS')
        self.assertFalse(voice.arm)                     # removed again, still exclusive

    def test_r_keeps_user_arm_on_fallback_track(self):
        voice = self.track('VOICE')
        self.select('VOICE')
        self.ring._toggle_arm(voice)                    # R: un-arm
        self.assertFalse(voice.arm)
        self.ring._toggle_arm(voice)                    # R: arm again -> user's arm now
        self.select('CHORDS')
        self.assertTrue(voice.arm)

    def test_auto_arm_audio_can_be_disabled(self):
        M.AUTO_ARM_AUDIO = False
        try:
            self.select('PAD')
            self.assertFalse(self.track('PAD').implicit_arm or self.track('PAD').arm)
        finally:
            M.AUTO_ARM_AUDIO = True

    def test_select_button_keeps_box_and_lit_select_cycles_mode(self):
        self.tap(M.SELECT + 5)
        self.assertEqual(self.song.view.selected_track.name, 'BASSLINE')
        self.assertEqual(self.offset(), 0)
        self.tap(M.SELECT + 5)                          # lit [] again
        self.assertEqual(M.MODES[self.ring._knob_mode], 'Device')
        self.assertEqual(len(self.ring.device_component.controls), 8)

    # --- knob modes
    def test_track_mode_maps_sends_pan_main(self):
        strip = self.ring._mixer.selected_strip()
        self.assertEqual(len(strip.sends), 6)
        self.assertIs(strip.pan, self.ring._knobs[M.PAN_KNOB])
        self.assertIs(self.ring._mixer.master_strip().volume, self.ring._knobs[M.MAIN_KNOB])

    def test_pan_mode_and_back(self):
        self.ring._step_knob_mode(2)                    # Track -> Pan
        self.assertIs(self.ring._mixer.channel_strip(3).pan, self.ring._knobs[3])
        self.assertIsNone(self.ring._mixer.selected_strip().sends)
        self.ring._step_knob_mode(1)                    # Pan -> Track
        self.assertIsNone(self.ring._mixer.channel_strip(3).pan)

    # --- session view navigation
    def test_scene_step_moves_selection_and_box_row_at_once(self):
        self.tap(M.DOWN)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[1])
        self.assertEqual(self.ring._session.scene_offset(), 1)
        self.assertEqual(self.ring._mixer.set_track_offset_calls, 0)   # rows don't touch strips

    def test_scene_step_stops_at_ends(self):
        self.tap(M.UP)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[0])

    def test_left_right_scroll_box_by_one(self):
        self.ring._set_track_offset(7)
        self.song.view.selected_track = self.song.tracks[7]
        self.flush()                                    # inside the box: no move
        self.assertEqual(self.offset(), 7)
        self.tap(M.LEFT)                                # to track 7 -> box scrolls by one
        self.assertEqual(self.offset(), 6)
        for _ in range(8):
            self.tap(M.RIGHT)
        self.assertEqual(self.song.view.selected_track, self.song.tracks[14])
        self.assertEqual(self.offset(), 7)              # selection at the box's right edge

    def test_click_inside_box_keeps_box(self):
        self.ring._set_track_offset(4)                  # box = tracks 4..11
        self.select('MELODY')                           # index 8, inside
        self.assertEqual(self.offset(), 4)
        self.assertEqual(self.song.view.selected_track.name, 'MELODY')

    def test_click_left_of_box_makes_track_first(self):
        self.ring._set_track_offset(6)                  # box = 6..13
        self.select('KICK')                             # index 2, left of the box
        self.assertEqual(self.offset(), 2)

    def test_click_right_of_box_makes_track_last(self):
        self.ring._set_track_offset(0)                  # box = 0..7
        self.select('VOICE')                            # index 11, right of the box
        self.assertEqual(self.offset(), 4)              # 11 is now the 8th track

    def test_click_far_right_near_end_keeps_box_full(self):
        self.select('RESAMPLE')                         # index 14 (last track)
        self.assertEqual(self.offset(), 7)              # box = 7..14, no empty strips

    # --- arrangement view navigation
    def test_arrangement_up_down_use_scroll_view(self):
        self.app_view.visible = 'Arranger'
        song = self.song

        def scroll(direction):
            i = song.tracks.index(song.view.selected_track)
            song.view.selected_track = song.tracks[i + (1 if direction == 'down' else -1)]
        self.app_view.on_scroll = scroll
        self.tap(M.DOWN)
        self.assertEqual(song.view.selected_track.name, 'DRUMS')
        self.assertEqual(self.app_view.scroll_calls[-1], ('down', 'Arranger'))

    def test_arrangement_fallback_when_scroll_does_nothing(self):
        self.app_view.visible = 'Arranger'
        self.tap(M.DOWN)
        self.assertEqual(self.song.view.selected_track.name, 'DRUMS')

    def test_arrangement_left_right_jump_locators(self):
        self.app_view.visible = 'Arranger'
        self.tap(M.LEFT)
        self.tap(M.RIGHT)
        self.assertEqual(self.song.cue_jumps, [-1, 1])

    # --- group banking
    def test_bank_jumps_between_groups(self):
        self.tap(M.BANK_RIGHT)
        self.assertEqual(self.offset(), 1)              # DRUMS
        self.tap(M.BANK_RIGHT)
        self.assertEqual(self.offset(), 4)              # BASS
        self.tap(M.BANK_LEFT)
        self.assertEqual(self.offset(), 1)
        self.tap(M.BANK_LEFT)
        self.assertEqual(self.offset(), 0)              # no group left: max 8, clamped

    def test_bank_selects_landing_track_so_arrows_continue(self):
        self.tap(M.BANK_RIGHT)
        self.tap(M.BANK_RIGHT)                          # box + selection on BASS (4)
        self.assertEqual(self.song.view.selected_track.name, 'BASS')
        self.tap(M.RIGHT)                               # continue from BASS
        self.assertEqual(self.song.view.selected_track.name, 'BASSLINE')
        self.assertEqual(self.offset(), 4)              # box did not jump

    def test_bank_without_groups_moves_eight(self):
        for t in self.song.tracks:
            t.is_foldable = False
        self.tap(M.BANK_RIGHT)
        self.assertEqual(self.offset(), 7)              # 8 tracks on, kept full (15 tracks)

    # --- transport
    def test_session_play_stop_selected_slot(self):
        self.select('CHORDS')
        slot = self.song.view.highlighted_clip_slot
        slot.clip = Clip()
        self.tap(M.PLAY)
        self.assertEqual(slot.fired, 1)                 # launches the selected clip
        self.assertEqual(self.song.view.selected_scene.fired, 0)
        self.ring._last_press.clear()                   # next press is "much later"
        self.tap(M.STOP)
        self.assertEqual(self.track('CHORDS').stopped, 1)
        self.assertFalse(self.song.is_playing)          # no global transport in Session

    def test_double_press_launches_scene_and_stops_all(self):
        self.select('CHORDS')
        self.tap(M.PLAY)
        self.tap(M.PLAY)                                # quick second press
        self.assertEqual(self.song.view.selected_scene.fired, 1)
        self.tap(M.PLAY)                                # third press = single again
        self.assertEqual(self.song.view.selected_scene.fired, 1)
        self.tap(M.STOP)
        self.tap(M.STOP)
        self.assertEqual(self.song.all_stopped, 1)

    def test_slow_presses_are_singles(self):
        self.select('CHORDS')
        self.tap(M.PLAY)
        self.ring._last_press[M.PLAY] -= 1.0            # pretend 1 s passed
        self.tap(M.PLAY)
        self.assertEqual(self.song.view.selected_scene.fired, 0)

    def test_unknown_cc_is_logged_once(self):
        self.ring.receive_midi((0xB0, 70, 127))
        self.ring.receive_midi((0xB0, 70, 0))
        self.assertEqual(sum('unmapped CC 70' in l for l in self.ring.logs), 1)

    def test_session_play_on_empty_slot_does_not_record(self):
        self.select('CHORDS')
        self.tap(M.PLAY)
        self.assertFalse(self.song.view.highlighted_clip_slot.has_clip)

    def test_unknown_button_is_logged_once(self):
        self.tap(80)
        self.tap(80)
        self.assertEqual(sum('unmapped button note 80' in l for l in self.ring.logs), 1)

    def test_transport(self):
        self.app_view.visible = 'Arranger'
        self.tap(M.PLAY)
        self.assertTrue(self.song.is_playing)
        self.tap(M.STOP)
        self.assertFalse(self.song.is_playing)
        self.tap(M.STOP)
        self.assertEqual(self.song.current_song_time, 0.0)
        self.tap(M.RECORD)
        self.assertTrue(self.song.record_mode)
        self.tap(M.REW)
        self.tap(M.FFWD)
        self.assertEqual(self.song.jumps, [-4.0, 4.0])

    # --- session record into the selected slot
    def _slot(self):
        return self.song.view.highlighted_clip_slot

    def test_record_into_empty_slot_arms_and_records(self):
        self.ring._auto_armed.clear()
        M.AUTO_ARM = False
        try:
            self.select('CHORDS')
            self.tap(M.DOWN)                            # scene 2
            self.tap(M.RECORD)
        finally:
            M.AUTO_ARM = True
        chords = self.track('CHORDS')
        self.assertTrue(chords.arm)
        self.assertTrue(self._slot().has_clip and self._slot().clip.is_recording)
        self.assertIs(self._slot(), chords.clip_slots[1])
        self.assertFalse(self.song.record_mode)         # arrangement untouched

    def test_record_again_stops_recording(self):
        self.select('CHORDS')
        self.tap(M.RECORD)
        self.tap(M.RECORD)
        self.assertTrue(self._slot().has_clip)
        self.assertFalse(self._slot().clip.is_recording)

    def test_record_on_filled_slot_toggles_session_record(self):
        self.select('CHORDS')
        self._slot().clip = Clip()
        self.tap(M.RECORD)
        self.assertTrue(self.song.session_record)
        self.tap(M.RECORD)
        self.assertFalse(self.song.session_record)

    def test_record_on_group_track_does_nothing(self):
        self.select('DRUMS')
        self.tap(M.RECORD)
        self.tick(M.STATUS_DELAY_TICKS + 1)
        self.assertIn('no recordable', self.ring.messages[-1])

    def test_record_led_shows_slot_recording(self):
        self.select('CHORDS')
        self.tick()
        self.ring.sent.clear()
        self.tap(M.RECORD)
        self.tick()
        self.assertIn((0x90, M.RECORD, 127), self.ring.sent)

    # --- faders
    def test_fader_value_scaling_and_pickup(self):
        vol = self.song.tracks[0].mixer_device.volume   # 0.85, fader is far below
        self.fader(0, 0.20)
        self.assertEqual(vol.value, 0.85)               # first message: direction unknown
        self.fader(0, 0.30)
        self.assertTrue(0.85 < vol.value < 1.0)         # moves up proportionally, no jump
        self.fader(0, 0.10)
        self.assertTrue(vol.value < 0.85)               # moves down proportionally
        for v in [0.2, 0.4, 0.6, 0.8, 0.95, 1.0]:
            self.fader(0, v)
        self.assertAlmostEqual(vol.value, 1.0, places=3)  # caught at the top
        self.fader(0, 0.5)
        self.assertAlmostEqual(vol.value, 0.5, places=2)  # then 1:1

    def test_fader_writes_one_automation_gesture(self):
        vol = self.song.tracks[1].mixer_device.volume
        vol.value = 0.5
        for v in [0.49, 0.5, 0.52, 0.55]:
            self.fader(1, v)
        self.assertEqual(vol.gestures, ['begin'])
        self.tick(M.GESTURE_IDLE_TICKS + 1)
        self.assertEqual(vol.gestures, ['begin', 'end'])

    def test_fader_past_end_of_set_is_ignored(self):
        self.song.set_visible(self.song.tracks[:3])     # set shrinks under a stale box
        self.ring._session.set_offsets(2, 0)            # (before the deferred clamp runs)
        self.fader(5, 0.5)                              # strip 6 has no track: ignored
        self.assertFalse(any('error' in line for line in self.ring.logs))

    # --- hold to repeat + status debounce
    def test_hold_repeats_then_stops_on_release(self):
        self.press(M.DOWN)                              # first step
        self.tick(M.REPEAT_DELAY_TICKS + 2)             # + 3 repeats
        self.release(M.DOWN)
        self.tick(5)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[4])

    def test_lost_release_stops_after_max(self):
        self.press(M.RIGHT)
        self.tick(M.REPEAT_MAX_TICKS + 2)
        self.assertEqual(self.ring._held, {})

    def test_status_bar_waits_until_released(self):
        before = len(self.ring.messages)
        self.press(M.DOWN)
        self.tick(M.REPEAT_DELAY_TICKS + 3)
        self.assertEqual(len(self.ring.messages), before)   # nothing while holding
        self.release(M.DOWN)
        self.tick(M.STATUS_DELAY_TICKS + 1)
        self.assertEqual(len(self.ring.messages), before + 1)
        self.assertTrue(self.ring.messages[-1].startswith('SMC: Scene'))

    # --- LEDs
    def test_leds_follow_state_and_are_cached(self):
        self.tick()
        self.track('KICK').mute = True
        self.ring.sent.clear()
        self.tick()
        self.assertIn((0x90, M.MUTE + 2, 127), self.ring.sent)
        self.ring.sent.clear()
        self.tick()
        self.assertEqual(self.ring.sent, [])            # unchanged -> nothing sent

    def test_refresh_state_resends_all_leds(self):
        self.tick()
        self.ring.sent.clear()
        self.ring.refresh_state()
        self.tick()
        self.assertGreaterEqual(len(self.ring.sent), 4 * M.NUM_TRACKS + 3)

    # --- MIDI routing / teardown
    def test_build_midi_map_forwards_buttons_and_faders(self):
        Live.MidiMap.forwarded.clear()
        self.ring.build_midi_map('handle')
        self.assertIn(('note', 0, M.DOWN), Live.MidiMap.forwarded)
        self.assertIn(('pb', 7), Live.MidiMap.forwarded)
        notes = [f for f in Live.MidiMap.forwarded if f[0] == 'note']
        self.assertEqual(len(notes), 128)               # SMC port only, channel 1 only
        self.assertTrue(all(ch == 0 for _, ch, _ in notes))

    def test_box_reclamps_when_tracks_are_removed(self):
        self.ring._set_track_offset(7)
        self.song.set_visible(self.song.tracks[:10])    # e.g. a group was folded
        self.flush()
        self.assertEqual(self.offset(), 2)              # 10 tracks: box = 2..9, still full

    def test_track_cache_refreshes_on_change(self):
        self.ring._visible_tracks()
        self.song.set_visible(self.song.tracks[:5])
        self.assertEqual(len(self.ring._visible_tracks()), 5)

    def test_box_never_runs_past_the_end(self):
        self.ring._set_track_offset(100)
        self.assertEqual(self.offset(), 7)

    def test_deferred_errors_are_logged_not_raised(self):
        def boom():
            raise RuntimeError('boom')
        self.ring._defer(boom)
        self.flush()                                    # must not raise
        self.assertTrue(any('error in boom' in l for l in self.ring.logs))

    def test_disconnect_releases_fallback_arms(self):
        self.select('VOICE')                            # fallback normal arm
        self.assertTrue(self.track('VOICE').arm)
        self.ring.disconnect()
        self.assertFalse(self.track('VOICE').arm)
        self.assertEqual(self.song.visible_tracks_listeners, [])

    def test_disconnect_removes_listeners_and_clears_leds(self):
        self.tick()
        self.ring.sent.clear()
        self.ring.disconnect()
        self.assertEqual(self.song.view.track_listeners, [])
        self.assertEqual(self.song.view.scene_listeners, [])
        self.assertTrue(all(v == 0 for (_, _, v) in self.ring.sent))

    def test_no_errors_logged(self):
        self.tap(M.DOWN)
        self.tap(M.RIGHT)
        self.tap(M.KNOB_PUSH + 0)
        self.tap(M.KNOB_PUSH + M.PAN_KNOB)
        self.tick(3)
        self.assertFalse([l for l in self.ring.logs if 'error' in l])


if __name__ == '__main__':
    unittest.main(verbosity=2)
