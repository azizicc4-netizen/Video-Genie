"""Run the whole pipeline for the painting set in config.py.

    python run_all.py          full 4K video
    python run_all.py test     six preview frames only (fast)
"""
import subprocess, sys

steps = [['regions.py'], ['compose.py'], ['render_audio.py'],
         ['render_video.py', 'test' if 'test' in sys.argv else 'full']]
for s in steps:
    print('==>', ' '.join(s), flush=True)
    subprocess.run([sys.executable] + s, check=True)
print('Done. Look in the output folder set in config.py.')
