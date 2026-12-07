"""Roles (how a part becomes music) and the instruments the user can pick."""

# role key -> settings. 'filter' says which pixels of the brushed area count:
#   coloured: has a hue (saturation > 0.22 and brightness > 0.18). Black/white/grey give no note.
#   bright:   brightness > 0.35 (a face or a lit object)
#   dark:     brightness < 0.32 (dark figures: they have no colour, so they become rhythm)
#   white:    no hue and brightness > 0.55 (clouds, snow, ice: no colour either, so rhythm too)
ROLES = {
    'chords': dict(label='Big area → chords', filter='coloured', glow=0.32, blur=5,
                   gain=1.0, pan=0.0, rhythm=False,
                   help='Every 2 s: the 3 most common notes in the strip (each at least 4%).'),
    'pad2': dict(label='Second big area → 2 notes', filter='coloured', glow=0.42, blur=5,
                 gain=0.8, pan=0.15, rhythm=False,
                 help='Every 2 s: up to 2 notes (each at least 15%), only where the area is really there.'),
    'strokes': dict(label='Lines / small strokes / stars', filter='coloured', glow=0.6, blur=5,
                    gain=0.9, pan=-0.25, rhythm=False,
                    help='Every half beat: the most common note in a thin strip. Higher in the painting = octave up.'),
    'focal': dict(label='Face / focal object', filter='bright', glow=0.28, blur=14,
                  gain=1.1, pan=0.0, rhythm=False,
                  help='One note held while the line crosses it, plus an accent an octave up at the accent point.'),
    'heartbeat': dict(label='Dark figure → heartbeat', filter='dark', glow=0.0, blur=8,
                      gain=0.9, pan=0.0, rhythm=True,
                      help='Black has no colour, so no note: a lub-dub on every beat while the line crosses it.'),
    'hits': dict(label='Dark figures → drum hits', filter='dark', glow=0.55, blur=8,
                 gain=0.9, pan=0.0, rhythm=True,
                 help='Black has no colour, so no note: two tom hits for each figure the line reaches.'),
    'white': dict(label='White / grey area → soft rhythm', filter='white', glow=0.0, blur=5,
                  gain=0.55, pan=0.2, rhythm=True,
                  help='White has no colour either, so no note: a soft hit every half beat; '
                       'the more white in the strip, the louder.'),
}

# General MIDI programs (0-based). 'drums' is channel 10.
INSTRUMENTS = [
    ('strings', 48), ('choir', 52), ('pizzicato', 45), ('voices', 53),
    ('piano', 0), ('celesta', 8), ('glockenspiel', 9), ('music box', 10), ('vibraphone', 11),
    ('marimba', 12), ('bells', 14), ('organ', 19), ('guitar', 24), ('violin', 40),
    ('cello', 42), ('harp', 46), ('slow strings', 49), ('synth strings', 50), ('trumpet', 56),
    ('horn', 60), ('oboe', 68), ('clarinet', 71), ('flute', 73), ('warm pad', 89),
    ('choir pad', 91), ('halo pad', 94),
    ('viola', 41), ('contrabass', 43), ('timpani', 47), ('tuba', 58), ('english horn', 69),
    ('bassoon', 70), ('sitar', 104), ('shamisen', 106), ('koto', 107), ('kalimba', 108),
    ('shakuhachi', 77),
    # space sounds, after NASA's sonifications (Chandra): struck for points of light, soft for clouds
    ('xylophone', 13), ('brass section', 61), ('pure tone', 79), ('space pad', 88), ('crystal', 98),
    ('drums', None),
]
PROGRAM = dict(INSTRUMENTS)

# Sounds for dark parts (black has no colour, so no note: they stay unpitched drums, channel 10).
# name -> (first hit, second hit) as General MIDI drum keys. 'drums' = the role's own sound (approved).
DRUMS = [
    ('drums', None), ('kick drum', (36, 35)), ('deep kick', (35, 35)), ('floor tom', (41, 41)),
    ('low toms', (41, 43)), ('high toms', (45, 47)), ('bongos', (61, 60)), ('congas', (64, 63)),
    ('timbales', (66, 65)), ('side stick', (37, 37)), ('hand clap', (39, 39)), ('shaker', (70, 70)),
    ('tambourine', (54, 54)), ('cowbell', (56, 56)), ('triangle', (81, 80)), ('bell cymbal', (53, 53)),
]
DRUM_KEYS = dict(DRUMS)
ROLE_DRUMS = {'heartbeat': (36, 35), 'hits': (41, 43), 'white': (70, 70)}


def drum_keys(instrument, role):
    return DRUM_KEYS.get(instrument) or ROLE_DRUMS.get(role, (36, 35))

DEFAULT_INSTRUMENT = {'chords': 'strings', 'pad2': 'choir', 'strokes': 'pizzicato',
                      'focal': 'voices', 'heartbeat': 'drums', 'hits': 'drums', 'white': 'drums'}
