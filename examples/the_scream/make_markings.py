"""Writes the_scream.zamelody.json from the hand-coded masks of the approved Scream Short.

These masks were drawn in code before the app existed. The app now does the same with the brush.
Run once:  python make_markings.py
"""
import os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src'))
from project import Project, hsv, encode_mask  # noqa: E402

IMG = np.asarray(Image.open(os.path.join(HERE, 'the_scream.jpg')).convert('RGB'))
H, W = IMG.shape[:2]
HUE, SAT, VAL = hsv(IMG)
yy, xx = np.mgrid[0:H, 0:W]
coloured = (SAT > 0.22) & (VAL > 0.18)

# rail top edge runs from about (150, 930) down to (1650, 1730)
rail_line = 930 + (xx - 150) * (800 / 1500)

face = ((xx - 885) / 125) ** 2 + ((yy - 1215) / 165) ** 2 <= 1
body = (xx > 650) & (xx < 1085) & (yy > 1360) & (VAL < 0.32)
figure_zone = face | ((xx > 650) & (xx < 1085) & (yy > 1360))
left_people = (xx < 180) & (yy > 760) & (yy < 1180) & (VAL < 0.30)
border = xx > 1625

sky = (yy < 565) & ~border & coloured
water = ((yy >= 565) & (yy < rail_line - 30) & ~figure_zone & ~border & ~left_people
         & (xx > 150) & coloured & (HUE > 170) & (HUE < 260))
rail = ((yy >= rail_line - 30) & ~figure_zone & ~border & coloured
        & ((HUE < 40) | (HUE > 340)) & (SAT > 0.45) & (VAL > 0.45))
face_px = face & (VAL > 0.35)

GOLD = [244, 211, 94]
parts = [
    dict(name='Sky', role='chords', instrument='strings', color=[255, 122, 47], mask=sky | (border & coloured)),
    dict(name='Water', role='pad2', instrument='choir', color=[110, 170, 255], mask=water),
    dict(name='Railing', role='strokes', instrument='pizzicato', color=GOLD, mask=rail),
    dict(name='Face', role='focal', instrument='voices', color=[242, 201, 160], mask=face_px,
         accent=[890, 1215]),                      # the open mouth
    dict(name='Figures', role='heartbeat', instrument='drums', color=[200, 200, 200], mask=body),
    dict(name='Figures', role='hits', instrument='drums', color=[200, 200, 200], mask=left_people),
]
for p in parts:
    p['mask'] = encode_mask(p['mask'])

data = dict(app='zamelody', version=1, painting='the_scream.jpg', title='The Scream',
            artist='Edvard Munch', year='1893', museum='National Museum of Norway', emoji='😱',
            parts=parts)
Project(os.path.join(HERE, 'the_scream.zamelody.json'), data).save()
print('wrote the_scream.zamelody.json')
