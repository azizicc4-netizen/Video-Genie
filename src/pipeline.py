"""Runs the steps for one painting. Used by the app and by run_all.py."""
import os
import subprocess

import config
import compose
import render_audio
import render_video
import report
import whole
from render_audio import no_window


def warnings_for(proj):
    w = []
    proj.shape
    fw, fh = proj.full_size
    if fw < 1500:
        w.append(f'The image is only {fw} px wide. The video is 4K (2160 px wide), so it will look soft. '
                 'Find a bigger image, or enlarge it with an upscaler such as Upscayl.')
    if whole.is_whole(proj):                       # groups are found automatically
        return w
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
    if whole.is_whole(proj):                       # 'whole painting' mode: colour groups, all at once
        score = whole.run(proj, log)
    else:
        score = compose.run(proj, log)
    log('Rendering audio...')
    render_audio.run(proj, score, log)
    log('Drawing the 6 test frames...')
    frames = render_video.test_frames(proj, score, log)
    if whole.is_whole(proj):
        whole.write_report(proj, score, warnings_for(proj))
        whole.zips(proj)
    else:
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


def check_music(proj, music):
    """Is the owner's track in sync? It should start with the line/music and be 60 s long. -> list of warnings."""
    import json
    import re
    start_ok = 2.0 if whole.is_whole(proj) else 4.0
    if proj.data.get('intro'):         # the opening's piano starts at 0.15 s
        start_ok = 0.15
    r = subprocess.run([config.FFMPEG, '-hide_banner', '-i', music, '-af', 'silencedetect=n=-50dB:d=0.3',
                        '-f', 'null', '-'], capture_output=True, text=True, **no_window())
    txt = r.stderr
    m = re.search(r'Duration: (\d+):(\d+):([\d.]+)', txt)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None
    first = re.search(r'silence_start: ([\d.]+)\s.*?silence_end: ([\d.]+)', txt, re.S)
    start = float(first.group(2)) if first and float(first.group(1)) < 0.05 else 0.0
    w = []
    if dur is not None and abs(dur - 60) > 0.5:
        w.append(f'Your track is {dur:.1f} s long, not 60 s. Export it from bar 1 to 60 s so it stays in sync.')
    if abs(start - start_ok) > 0.4:
        if proj.data.get('intro'):
            w.append(f'The music starts at {start:.1f} s; with the opening it should start right away (the '
                     f'0_intro_piano MIDI plays from 0.15 s; the other parts from 8 s). Export from bar 1.')
        else:
            w.append(f'The music starts at {start:.1f} s; it should start at {start_ok:g} s (the MIDI files start at '
                     f'bar 1, with {start_ok:g} s of silence). Export from bar 1, without trimming the start.')
    return w, dur, start


def replace_audio(proj, music, log=print):
    """Put the owner's own final music on the finished video (video stream copied, not re-encoded).
    The music is brought to YouTube loudness first: -14 LUFS, true peak -1.5 dB (two-pass loudnorm)."""
    import json
    src = os.path.join(proj.out, 'short_4k.mp4')
    if not os.path.exists(src):
        raise FileNotFoundError('Export the video first.')
    warns, _, _ = check_music(proj, music)
    for x in warns:
        log('Warning: ' + x)
    r = subprocess.run([config.FFMPEG, '-hide_banner', '-i', music, '-af',
                        'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True, **no_window())
    j = r.stderr[r.stderr.rindex('{'):r.stderr.rindex('}') + 1]
    m = json.loads(j)
    af = ('loudnorm=I=-14:TP=-1.5:LRA=11:linear=true:'
          f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
          f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}")
    out = os.path.join(proj.out, 'short_4k_final_music.mp4')
    subprocess.run([config.FFMPEG, '-loglevel', 'error', '-y', '-i', src, '-i', music,
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', af, '-ar', '48000',
                    '-c:a', 'aac', '-b:a', '256k',
                    '-t', str(compose.END), '-movflags', '+faststart', out], check=True, **no_window())
    log('Done: ' + out)
    return out, warns
