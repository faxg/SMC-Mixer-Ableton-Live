class _Strip:
    def __init__(self):
        self.pan = None
        self.sends = None
        self.volume = None

    def set_pan_control(self, control):
        self.pan = control

    def set_send_controls(self, controls):
        self.sends = controls

    def set_volume_control(self, control):
        self.volume = control


class MixerComponent:
    def __init__(self, num_tracks):
        self._strips = [_Strip() for _ in range(num_tracks)]
        self._selected = _Strip()
        self._master = _Strip()
        self.track_offset = 0
        self.set_track_offset_calls = 0
        self.name = ''

    def channel_strip(self, index):
        return self._strips[index]

    def selected_strip(self):
        return self._selected

    def master_strip(self):
        return self._master

    def set_track_offset(self, offset):
        self.set_track_offset_calls += 1
        self.track_offset = offset
