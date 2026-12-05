"""Run the whole pipeline from the command line (the app does the same with buttons).

    python run_all.py                       The Scream, full 4K video
    python run_all.py test                  The Scream, notes + audio + six preview frames (fast)
    python run_all.py path/to/x.zamelody.json [test]
"""
import os
import sys
import time

import config
import pipeline
from project import Project, copy_project

args = [a for a in sys.argv[1:] if a != 'test']
path = args[0] if args else os.path.join(config.EXAMPLES, 'the_scream', 'the_scream.zamelody.json')
proj = Project(path)
if os.path.abspath(proj.folder).startswith(os.path.abspath(config.EXAMPLES)):
    proj = copy_project(path, config.PROJECTS)     # keep the example folder clean
if not pipeline.check_ffmpeg():
    sys.exit(config.FFMPEG_HELP)
for w in pipeline.warnings_for(proj):
    print('WARNING:', w)
t0 = time.time()
if 'test' in sys.argv:
    pipeline.preview(proj)
else:
    last = [0]

    def progress(i, n):
        if i - last[0] >= 150 or i == n:
            last[0] = i
            el = time.time() - t0
            print(f'{i}/{n} frames, {el:.0f} s', flush=True)
    pipeline.export(proj, progress=progress)
print(f'Done in {time.time() - t0:.0f} s. Look in {proj.out}')
