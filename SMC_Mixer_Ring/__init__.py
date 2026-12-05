# SMC-Mixer Ring: Mackie-protocol control surface for the M-VAVE SMC-Mixer
# with a visible session box (track ring) in Live.
from .SMCMixerRing import SMCMixerRing


def create_instance(c_instance):
    return SMCMixerRing(c_instance)
