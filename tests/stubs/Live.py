"""Minimal stand-in for Ableton's `Live` module, just enough to unit-test the script."""


class _MapMode:
    relative_signed_bit = 'relative_signed_bit'


class MidiMap:
    MapMode = _MapMode
    forwarded = []

    @staticmethod
    def forward_midi_note(script, handle, channel, note):
        MidiMap.forwarded.append(('note', channel, note))

    @staticmethod
    def forward_midi_cc(script, handle, channel, cc):
        MidiMap.forwarded.append(('cc', channel, cc))

    @staticmethod
    def forward_midi_pitchbend(script, handle, channel):
        MidiMap.forwarded.append(('pb', channel))


class _NavDirection:
    up, down, left, right = 'up', 'down', 'left', 'right'


class _AppView:
    NavDirection = _NavDirection

    def __init__(self):
        self.visible = 'Session'
        self.scroll_calls = []
        self.on_scroll = None           # test hook: callable(direction)

    def is_view_visible(self, name):
        return name == self.visible

    def scroll_view(self, direction, view_name, modifier):
        self.scroll_calls.append((direction, view_name))
        if self.on_scroll:
            self.on_scroll(direction)


class _Application:
    View = _AppView

    def __init__(self):
        self.view = _AppView()


class Application:
    Application = _Application
    _app = _Application()

    @staticmethod
    def get_application():
        return Application._app
