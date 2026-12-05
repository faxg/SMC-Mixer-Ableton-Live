class SessionComponent:
    def __init__(self, num_tracks, num_scenes):
        self._track_offset = 0
        self._scene_offset = 0
        self.set_offsets_calls = 0
        self.name = ''

    def track_offset(self):
        return self._track_offset

    def scene_offset(self):
        return self._scene_offset

    def set_offsets(self, track_offset, scene_offset):
        self.set_offsets_calls += 1
        self._track_offset, self._scene_offset = track_offset, scene_offset
