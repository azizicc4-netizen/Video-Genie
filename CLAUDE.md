# Zamelody Art-to-Music: project brief

## What this is
A Windows desktop app for the YouTube channel **Zamelody**. It turns a painting into music using the
painting's real colours, then makes a finished vertical YouTube Short of it. The owner (Aziz) produces
the final music himself from the MIDI files the app exports, then puts his music back on the video.

`src/` already contains a **working pipeline**, written for one example painting (Munch's *The Scream*,
in `examples/`). It produced a finished, approved Short. Your job is to turn it into an app that does
the same for **any** painting, with the same quality and the same look. Do not change the method or
the visual style unless asked; the rules below were decided and refined with the owner.

Run the current pipeline: `cd src && python run_all.py test` (6 preview frames, ~10 s) or
`python run_all.py` (full 4K video, ~6 min). Settings are in `src/config.py`.

## The app (what to build)
- **Windows desktop app**, simple enough for a non-programmer. Prefer a local web UI (Gradio or a small
  Flask page that opens in the browser) or PySide6. One window, step by step:
  1. **Open painting** (jpg/png). Fields: title, artist, year.
  2. **Mark the parts.** The user brushes over each element (sky, water, a face, stars, buildings...),
     names it, and picks its instrument and role from dropdowns. Show the colour and the note(s) the
     formula gives for that part, live. Save/load the markings as JSON so a painting can be redone.
     (Later, optional: auto-suggest parts with Segment Anything, and let Claude name them. Keep manual
     marking as the reliable default.)
  3. **Preview**: the 6 test frames plus a short audio preview.
  4. **Export** into one folder per painting: MIDI stems, audio stems, preview mix, the 4K Short,
     `description.txt`, and a `report.txt` (table of part → instrument → notes, plus an honest note
     on what the formula did, e.g. "the sky colours are so close that the notes clash").
- Show progress during the long video render. Never freeze the window.
- Package it so it runs by double-clicking (PyInstaller or a .bat launcher). Needs ffmpeg: bundle it or
  check for it on start and explain how to install it.
- Keep all text in English; the owner also reads Persian, so short, plain wording.

## The formula (the heart of the channel; never change it)
For every colour:
1. RGB (sRGB) → CIE 1931 xy chromaticity (D65 white point 0.3127, 0.3290).
2. **Dominant wavelength** (nm): the spectral locus point in the direction of the colour from white.
   Purples (non-spectral) map to 700 nm. See `colornote.py`.
3. `THz = 299792.458 / wavelength_nm`
4. **`f = 27.5 × 2^((THz − 384.35) / 55.8)`**
5. Round to the nearest MIDI note.
- **Black, white and grey have no hue, so they get no note.** They become percussion/rhythm instead
  (e.g. dark figures → drums, a heartbeat). Say this on screen in the legend: "black = no note".
- Consequence worth telling viewers: red/orange light has the lowest frequency, so warm colours sound
  low and blues sound high.
- Do not shift notes into a key or "fix" clashes. The notes must honestly come from the colours.
  Only the **octave** may change, by the rule "higher in the painting = octave up" for small or
  point-like elements.

## How parts become music (current rules, in `compose.py`)
- Tempo **60 BPM** (1 beat = 1 second), so the scan line and the MIDI stay locked.
- Timeline (60 s): silence 0–4 s, the scan line crosses the painting **left to right from 4 s to
  56 s**, last chord rings and fades to 60 s. Screen x maps linearly to time.
- **Big areas → chords/drones** (e.g. sky → strings): every 2 s, the 3 most common notes in the strip
  the line is crossing (each ≥ 4% of that strip's pixels) form the chord.
- **Second big area** (e.g. water → choir): every 2 s, up to 2 notes, each ≥ 15% of the strip, only if
  the area is really there (> ~1500 px in the strip).
- **Lines/edges/small strokes** (e.g. railing → pizzicato): every half beat, the most common note in a
  thin strip; octave up if the element is high in the painting.
- **A face or focal object** (e.g. face → voices): held while the line crosses it, plus one accent an
  octave up at its most important point (the open mouth).
- **Dark figures** → drums; a figure in the centre can be a heartbeat (lub-dub every beat).
- Velocity follows how strong the colour is (saturation) or how much of the element is in the strip.
- Each part = one MIDI file, all starting at bar 1, tempo 60, named like `1_sky_strings.mid`.
  GM programs: strings 48, choir 52, pizzicato 45, voice oohs 53, drums on channel 10.
  For new paintings let the user pick from a list including piano 0, celesta 8, bells 14, harp 46,
  cello 42, horn 60, flute 73, pads.

## Audio
- Preview mix rendered from the MIDI with a General MIDI SoundFont (`assets/soundfont.sf2`, via the
  `tinysoundfont` package). Each part also exported as its own WAV stem.
- Light reverb, then loudness **−14 LUFS, true peak −1.5 dB** (YouTube). No sound before the line
  starts; 2.5 s gentle fade at the end.
- The owner will replace this with his own production, so the stems and MIDI matter most.
- Later: an "import my final music" button that swaps the audio on the finished video.

## The video style (approved; keep it exactly)
- **2160 × 3840 (4K vertical), 30 fps**, H.264 high profile, CRF 17, yuv420p, AAC 256k, faststart.
- Background near-black `#0B0B0B`.
- Painting full width (2160 px), bottom-aligned; its **top edge melts into the black** with a 340 px
  smoothstep fade (no hard edge).
- Top area, centred:
  - Title in **Anton**, white, uppercase (245 px, at y ≈ 215).
  - "Artist  ·  Year" in **Inter Medium**, gold `#F4D35E` (92 px, at y ≈ 525).
  - From 0 s: "Every colour has a frequency." / "Here, every frequency becomes a note." (Inter 70 px),
    plus a legend: coloured dot + "Part → instrument", 2 columns, and "black = no note".
    Visible until **20 s**, fades out 19–20 s.
  - From 20 s: **"NOW PLAYING"** panel: one row per part that is sounding, coloured dot,
    "Part · instrument" on the left, the current note names on the right in the part's colour.
  - After the scan: "Which painting should I / turn into music next?"
- The owner asked for the text to sit **low, close to the painting**, away from the YouTube Shorts top
  icons. Keep all text out of the bottom 20% of the frame (Shorts buttons/caption live there).
- **Scan line**: thin white line (~6 px) with a soft halo, over the painting only.
- **Glow**: as the line passes, the pixels of the parts that are sounding brighten softly near the
  line (Gaussian falloff ~75 px). The face brightens while the voices sing and pulses gently on each
  heartbeat. Glows must stay subtle; the painting must never turn white.
- **Never change the painting's colours** (no filters, no saturation boost): the notes come from them.
- Fade to black over the last 0.8 s.
- Part colours in the UI: sky orange (255,122,47), water blue (110,170,255), railing gold, face
  (242,201,160), drums grey (200,200,200). For new parts, take the dot colour from the part's own
  average colour.

## YouTube description (template)
```
What does [Artist]'s [Title] sound like? [emoji]🎧

Every note in this video comes from the painting itself. Each colour has its own real light frequency,
and that frequency becomes a musical note. As the line moves from left to right, the painting plays itself.

[emoji] [Part] → [instrument]      (one line per part)
[emoji] [Dark part] → drums (black has no colour, so no note)

[One honest sentence about what the formula did in this painting.]

Painting: [Artist], [Title] ([Year]), [Museum]

Which painting should I turn into music next? Tell me in the comments 👇

#[Title] #[Artist] #ArtToMusic #Sonification #Synesthesia #Zamelody #Shorts
```

## Source images
Public-domain paintings in high resolution: museum sites (Met Open Access, Rijksmuseum, National
Museum of Norway...), Google Arts & Culture, Wikimedia Commons. Warn if the image is smaller than
~1500 px wide (suggest an upscaler such as Upscayl) because the video is 4K.

## Ideas for later (not now)
- A **space mode** in the style of NASA's sonifications: scan left→right or as a clockwise radar from
  12 o'clock; height (or distance from centre) → pitch; brightness → volume; each telescope/light
  layer → its own instrument; stars plucked, clouds bowed.
- A small **Lissajous** shape in a corner that moves with the music (left channel = x, right = y).

## Files
- `src/config.py` – paths, title, artist line, fonts, soundfont, ffmpeg.
- `src/colornote.py` – colour → wavelength → THz → frequency → note (the formula).
- `src/regions.py` – the element masks. **Currently hand-coded for The Scream**; the app replaces this
  with the user's brush markings.
- `src/compose.py` – notes and MIDI stems; writes `events.json` used by audio and video.
- `src/render_audio.py` – stems, preview mix, reverb, loudness.
- `src/render_video.py` – the 4K Short (`test` = 6 preview frames).
- `src/run_all.py` – runs everything.
- `assets/` – Anton and Inter fonts (OFL), TimGM6mb SoundFont (GPL-2), with their licence files.
