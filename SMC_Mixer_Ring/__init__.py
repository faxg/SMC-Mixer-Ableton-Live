"""SMC-Mixer Ring: Ableton Live control surface for the M-VAVE SMC-Mixer.

Live loads every folder in "Remote Scripts" as a package and calls
create_instance() once, when the script is chosen in Settings -> Tempo & MIDI
or when Live starts. See SMCMixerRing.py for how the script works.
"""
from .SMCMixerRing import SMCMixerRing


def create_instance(c_instance):
    return SMCMixerRing(c_instance)
