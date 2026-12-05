"""Runs the steps for one painting. Used by the app and by run_all.py."""
import os
import subprocess

import config
import compose
import render_audio
import render_video
import report
from render_audio import no_window


def warnings_for(proj):
    w = []
    proj.shape
    fw, fh = proj.full_size
    if fw < 1500:
        w.append(f'The image is only {fw} px wide. The video is 4K (2160 px wide), so it will look soft. '
                 'Find a bigger image, or enlarge it with an upscaler such as Upscayl.')
    if not proj.tracks():
        w.append('No parts are marked yet.')
    if len(proj.tracks()) > 8:
        w.append('More than 8 parts: the legend and the NOW PLAYING panel will be crowded.')
    return w


def check_ffmpeg():
    try:
        subprocess.run([config.FFMPEG, '-version'], capture_output=True, check=True, **no_window())
        return True
    except Exception:
        return False


def preview(proj, log=print):
    """Notes, MIDI, stems, preview mix, 6 test frames, report. About 10-20 s."""
    log('Composing notes from the colours...')
    score = compose.run(proj, log)
    log('Rendering audio...')
    render_audio.run(proj, score, log)
    log('Drawing the 6 test frames...')
    frames = render_video.test_frames(proj, score, log)
    report.write(proj, score, warnings_for(proj))
    return score, frames


def export(proj, log=print, progress=None, cancel=None):
    """Everything in preview(), then the full 4K Short."""
    score, _ = preview(proj, log)
    log('Rendering the 4K video...')
    out = os.path.join(proj.out, 'short_4k.mp4')
    render_video.full_video(proj, score, os.path.join(proj.out, 'preview_mix.wav'), out, progress, cancel)
    log('Done: ' + out)
    return out


def replace_audio(proj, music, log=print):
    """Put the owner's own final music on the finished video (video stream copied, not re-encoded)."""
    src = os.path.join(proj.out, 'short_4k.mp4')
    if not os.path.exists(src):
        raise FileNotFoundError('Export the video first.')
    out = os.path.join(proj.out, 'short_4k_final_music.mp4')
    subprocess.run([config.FFMPEG, '-loglevel', 'error', '-y', '-i', src, '-i', music,
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k',
                    '-t', str(compose.END), '-movflags', '+faststart', out], check=True, **no_window())
    log('Done: ' + out)
    return out
