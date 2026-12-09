"""App-wide settings: paths, fonts, SoundFont, ffmpeg.

The settings for one painting (title, artist, parts...) live in its markings file
(`<name>.zamelody.json`), which the app writes. See project.py.
"""
import os
import shutil
import sys

if getattr(sys, 'frozen', False):                  # running as the packaged .exe
    ROOT = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    APP_DIR = os.path.dirname(sys.executable)
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    APP_DIR = ROOT

ASSETS = os.path.join(ROOT, 'assets')
EXAMPLES = os.path.join(ROOT, 'examples')

# Where the app keeps one folder per painting.
PROJECTS = os.environ.get('ZAMELODY_PROJECTS') or os.path.join(APP_DIR, 'Zamelody Projects')

# A General MIDI SoundFont (.sf2) for the preview mix. TimGM6mb is bundled; you can put a better
# one (e.g. GeneralUser GS) at assets/soundfont.sf2.
SOUNDFONT = os.path.join(ASSETS, 'soundfont.sf2')
# 'Whole painting' mode uses the more realistic GeneralUser GS (S. Christian Collins, free licence).
SOUNDFONT_GS = os.path.join(ASSETS, 'GeneralUser-GS.sf2')

# Fonts (free from Google Fonts): Anton for the title, Inter for the rest.
FONT_TITLE = os.path.join(ASSETS, 'fonts', 'Anton-Regular.ttf')
FONT_REGULAR = os.path.join(ASSETS, 'fonts', 'Inter-Regular.otf')
FONT_MEDIUM = os.path.join(ASSETS, 'fonts', 'Inter-Medium.otf')
FONT_SEMIBOLD = os.path.join(ASSETS, 'fonts', 'Inter-SemiBold.otf')


def find_ffmpeg():
    """ffmpeg path, or None. Order: ZAMELODY_FFMPEG, ffmpeg next to the app, PATH, imageio-ffmpeg."""
    env = os.environ.get('ZAMELODY_FFMPEG')
    if env and os.path.exists(env):
        return env
    exe = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    for d in (APP_DIR, os.path.join(APP_DIR, 'ffmpeg'), os.path.join(APP_DIR, 'ffmpeg', 'bin'), ROOT):
        p = os.path.join(d, exe)
        if os.path.exists(p):
            return p
    p = shutil.which('ffmpeg')
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


FFMPEG = find_ffmpeg() or 'ffmpeg'

FFMPEG_HELP = (
    'ffmpeg was not found. It is needed for the audio and the video.\n'
    'Easiest fix: open a command window and run:  pip install imageio-ffmpeg\n'
    'Or download ffmpeg from https://www.gyan.dev/ffmpeg/builds/ (release essentials), unzip it, '
    'and put ffmpeg.exe in the same folder as this app.')
