"""Settings for one painting. Edit these, or let the app fill them in."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PAINTING = os.path.join(ROOT, 'examples', 'the_scream', 'the_scream.jpg')
TITLE = 'THE SCREAM'
ARTIST_LINE = 'Edvard Munch  ·  1893'

OUT = os.path.join(ROOT, 'output', 'the_scream')
WORK = os.path.join(OUT, 'work')            # events.json, mixes, test frames

# A General MIDI SoundFont (.sf2) for the preview mix, TimGM6mb is bundled; swap in a better one (e.g. GeneralUser GS).
SOUNDFONT = os.path.join(ROOT, 'assets', 'soundfont.sf2')

# Fonts (free from Google Fonts): Anton for the title, Inter for the rest.
FONT_TITLE = os.path.join(ROOT, 'assets', 'fonts', 'Anton-Regular.ttf')
FONT_REGULAR = os.path.join(ROOT, 'assets', 'fonts', 'Inter-Regular.otf')
FONT_MEDIUM = os.path.join(ROOT, 'assets', 'fonts', 'Inter-Medium.otf')
FONT_SEMIBOLD = os.path.join(ROOT, 'assets', 'fonts', 'Inter-SemiBold.otf')

FFMPEG = 'ffmpeg'                            # or the full path to ffmpeg.exe

os.makedirs(WORK, exist_ok=True)


def work(name):
    return os.path.join(WORK, name)
