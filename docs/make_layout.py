"""Draws docs/layout.svg (the SMC-Mixer reference card).

    python docs/make_layout.py && rsvg-convert -w 1600 docs/layout.svg -o docs/layout.png

Physical layout of the SMC-Mixer: per strip a knob on top, then the fader with
the four buttons M / S / R / [] stacked vertically to its right; BT and Shift
in the top right corner next to knob 8; one horizontal row of transport and
navigation buttons along the bottom.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, '..', 'SMC_Mixer_Ring', 'SMCMixerRing.py'), encoding='utf-8') as f:
    VERSION = re.search(r"^VERSION = '([^']+)'", f.read(), re.M).group(1)   # single source of truth
W, H = 1340, 860
FONT = 'DejaVu Sans, Arial, sans-serif'
out = []


def add(svg):
    out.append(svg)


def text(x, y, s, size=13, color='#343a40', weight='normal', anchor='start'):
    add('<text x="%s" y="%s" font-size="%s" font-weight="%s" fill="%s" text-anchor="%s">%s</text>'
        % (x, y, size, weight, color, anchor, s))


def button(x, y, w, h, label, color, size=13):
    add('<rect x="%s" y="%s" width="%s" height="%s" rx="5" fill="#fff" stroke="%s" stroke-width="2.5"/>'
        % (x, y, w, h, color))
    text(x + w / 2, y + h / 2 + size * 0.36, label, size, color, 'bold', 'middle')


# ---------------------------------------------------------------- frame
add('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="%s">'
    % (W, H, W, H, FONT))
add('<rect width="%d" height="%d" fill="#fff"/>' % (W, H))
text(40, 40, 'SMC-Mixer → Ableton Live 12.4 · "SMC_Mixer_Ring" %s' % VERSION, 24, '#212529', 'bold')
text(40, 64, 'DAW mode · Control Surface = SMC_Mixer_Ring · the 8 strips = the 8 tracks inside Live\'s box',
     14, '#495057')
add('<rect x="30" y="85" width="%d" height="520" rx="18" fill="#f1f3f5" stroke="#868e96" stroke-width="2"/>'
    % (W - 60))

# ---------------------------------------------------------------- strips
STRIP_X0, STRIP_W = 70, 140
ROWS = [('M', '#f59f00'), ('S', '#1c7ed6'), ('R', '#e03131'), ('□', '#2f9e44')]
for i in range(8):
    x = STRIP_X0 + i * STRIP_W
    knob_x = x + 70
    text(knob_x, 112, str(i + 1), 13, '#495057', 'bold', 'middle')
    add('<circle cx="%d" cy="148" r="24" fill="#dee2e6" stroke="#495057" stroke-width="2"/>' % knob_x)
    add('<line x1="%d" y1="148" x2="%d" y2="128" stroke="#212529" stroke-width="3"/>' % (knob_x, knob_x))
    add('<circle cx="%d" cy="184" r="4" fill="#fa5252" stroke="#c92a2a"/>' % knob_x)   # fader LED
    # fader, with the buttons stacked vertically to its right
    fx = x + 40
    for j, (label, color) in enumerate(ROWS):
        button(x + 72, 214 + j * 44, 46, 32, label, color)
    add('<rect x="%d" y="208" width="8" height="190" rx="4" fill="#adb5bd"/>' % (fx - 4))
    add('<rect x="%d" y="292" width="34" height="22" rx="4" fill="#495057"/>' % (fx - 17))

# ------------------------------------- top right corner: BT and Shift (device only)
cx = STRIP_X0 + 8 * STRIP_W + 20
button(cx, 126, 62, 30, 'BT', '#868e96', 12)
button(cx, 166, 62, 30, 'Shift', '#868e96', 12)
text(cx + 31, 214, 'device only,', 10, '#868e96', 'normal', 'middle')
text(cx + 31, 227, 'no MIDI to Live', 10, '#868e96', 'normal', 'middle')

# ---------------------------------------------- bottom row: transport + navigation
BOTTOM = [('▶', 'Play', '#212529'), ('❚❚', 'Pause/Stop', '#212529'), ('●', 'Rec', '#e03131'),
          ('◀◀', 'Rew', '#212529'), ('▶▶', 'FF', '#212529'),
          ('«', 'Bank', '#7048e8'), ('»', 'Bank', '#7048e8'),
          ('▲', '', '#0c8599'), ('▼', '', '#0c8599'), ('◀', '', '#0c8599'), ('▶', '', '#0c8599')]
bx, bw, gap = 70, 82, 16
for k, (sym, cap, color) in enumerate(BOTTOM):
    x = bx + k * (bw + gap) + (24 if k >= 5 else 0) + (24 if k >= 7 else 0)   # small group gaps
    button(x, 452, bw, 40, sym, color, 16)
    if cap:
        text(x + bw / 2, 512, cap, 11, '#495057', 'normal', 'middle')
text(bx + 2.5 * (bw + gap) - gap / 2, 545, 'Session: Play = clip (2× scene) · Pause/Stop = track (2× all) · Rec = record into slot',
     12, '#495057', 'normal', 'middle')
text(bx + 5 * (bw + gap) + 24 + bw + gap / 2, 545, '« » prev / next group', 12, '#7048e8', 'normal', 'middle')
text(bx + 7 * (bw + gap) + 48 + 2 * (bw + gap) - gap / 2, 545, 'Session: ▲▼ scenes · ◀▶ tracks', 12, '#0c8599',
     'normal', 'middle')
text(bx + 7 * (bw + gap) + 48 + 2 * (bw + gap) - gap / 2, 563, 'Arrangement: ▲▼ tracks · ◀▶ locators', 12,
     '#0c8599', 'normal', 'middle')
text(W / 2, 592, '(physical spacing approximate)', 11, '#868e96', 'normal', 'middle')

# ---------------------------------------------------------------- legend
y = 645
text(40, y, 'Per strip (track n in the box)', 16, '#212529', 'bold')
rows = [('Fader', 'Volume · catches up smoothly, nothing sent back → fader LED stays calm'),
        ('M · S · R', 'Mute (lit = muted) · Solo · Arm toggle (also switches auto-arm off)'),
        ('□', 'Select track (auto-arm) · press the lit □ again = next knob mode'),
        ('Knob push', 'Track mode: K1–6 send off, K7 pan centre · Pan mode: pan centre'),
        ('Rew / FF', 'Jump 1 bar · hold arrows / Rew / FF to repeat')]
for k, (c, d) in enumerate(rows):
    text(40, y + 28 + k * 24, c, 13, '#343a40', 'bold')
    text(140, y + 28 + k * 24, d)
text(800, y, 'Knob modes (lit □ again)', 16, '#212529', 'bold')
for k, t in enumerate(['TRACK (default): selected track', '  K1–K6 Send A–F · K7 Pan · K8 Main',
                       'DEVICE: selected device params 1–8', '  racks = Macros · plug-ins = Configured',
                       'PAN: pan of the 8 tracks in the box']):
    add('<text x="800" y="%d" font-size="13" fill="#343a40" xml:space="preserve">%s</text>' % (y + 28 + k * 24, t))
text(40, H - 40, 'Box: stays put while the selected track is inside it; otherwise scrolls just enough '
     '(track becomes first or last). Always covers 8 tracks.', 12, '#495057')
add('</svg>')

with open(os.path.join(HERE, 'layout.svg'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
