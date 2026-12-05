"""Minimal stand-ins for Live's `_Framework` package (test use only)."""
import contextlib


class ControlSurface:
    current_song = None

    def __init__(self, c_instance):
        self._c_instance = c_instance
        self.scheduled = []
        self.messages = []
        self.logs = []
        self.sent = []
        self.rebuilds = 0
        self.highlight = None
        self.device_component = None

    def song(self):
        return ControlSurface.current_song

    @contextlib.contextmanager
    def component_guard(self):
        yield

    def schedule_message(self, delay, callback):
        self.scheduled.append(callback)

    def show_message(self, text):
        self.messages.append(text)

    def log_message(self, text):
        self.logs.append(text)

    def _send_midi(self, midi):
        self.sent.append(tuple(midi))

    def set_highlighting_session_component(self, session):
        self.highlight = session

    def set_device_component(self, device):
        self.device_component = device

    def request_rebuild_midi_map(self):
        self.rebuilds += 1

    def build_midi_map(self, handle):
        pass

    def receive_midi(self, midi_bytes):
        pass

    def update_display(self):
        pass

    def refresh_state(self):
        pass

    def disconnect(self):
        pass
