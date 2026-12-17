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
- **2160 × 3840 (4K vertical), 30 fps**, H.264 high profile, yuv420p, AAC 256k, faststart. Video bitrate
  40 Mbps (35–50; YouTube's 4K recommendation; was CRF 17 ≈ 2 Mbps, which the owner found did not look 4K).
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
- `Zamelody.bat` – double-click to start (first run sets up `.venv`). `build_exe.bat` + `zamelody.spec`
  make a PyInstaller folder build (`dist/Zamelody/Zamelody.exe`).
- `src/app.py` – the app: a local Flask server + the page in `src/web/` (opens in the browser).
  Long jobs run in a background thread with progress; the page never freezes.
- `src/project.py` – one painting = one folder in `Zamelody Projects/` with the image and
  `<name>.zamelody.json` (details + parts: name, role, instrument, dot colour, accent point, optional
  colour pick, and the brushed mask). Paintings over 3000 px are analysed at 3000 px.
- `src/instruments.py` – the roles (how a part becomes music) and the GM instrument list.
- `src/config.py` – app-wide paths, fonts, soundfont, ffmpeg (PATH, next to the app, or imageio-ffmpeg).
- `src/colornote.py` – colour → wavelength → THz → frequency → note (the formula).
- `src/compose.py` – notes and MIDI stems from the parts; writes `work/events.json`.
- `src/render_audio.py` – stems, preview mix, reverb, loudness.
- `src/render_video.py` – the 4K Short and the 6 preview frames.
- `src/style.py` – the look of the video text, set by the user in step 3 ("Look of the video"):
  background colour; font + colour of the title, the artist line (also NOW PLAYING), the other text, and a
  "bottom line" about the method. Defaults = the approved look. Saved per painting as `style`; "Use for new
  paintings" writes `Zamelody Projects/style_defaults.json`. Fonts: bundled + the computer's own fonts.
- `src/updater.py` – automatic updates for the Windows install: checks the GitHub branch every 15 min,
  "Update now" downloads it, replaces only the app files (never `Zamelody Projects` or `.venv`), writes
  `version.txt`, and quits with code 3; `Zamelody.bat` then restarts the app (and swaps in a new launcher /
  installs new requirements if needed). Off for the .exe build and for a git checkout.
- `src/namer.py` – "✨ What is this?" / "✨ Name all": Claude Opus 5.5 looks at the marked area (whole painting
  with the part outlined + a close-up) and gives a short name only (no instrument). The API key is entered once
  in the app and kept in `settings.json` next to the app (never in git). Parts are still marked by hand.
  Also "✨ Recognise this painting" (step 1: title, artist, year, museum, emoji; leaves them alone if not sure)
  and "✨ Improve with Claude" for the description: Claude only picks the emojis and writes the one honest
  sentence from the report's facts; the template stays. Saved as `claude_desc` with a fingerprint, so the
  sentence is dropped automatically if the parts or notes change. No mood-based key/tempo: notes stay honest.
- `src/phone.py` – "📱 Phone": a second listener on the home network + a QR code, so the owner can use the
  app in his phone's browser (same Wi-Fi; the computer does the work). A phone gets in only with the QR
  code's secret (kept in `settings.json`; then a cookie). The page has a phone layout (max-width 820px).
- `src/report.py` – `description.txt` and `report.txt` (honest notes on what the formula did).
- `src/pipeline.py`, `src/run_all.py` – run the steps (app / command line).
- `examples/the_scream/` – the approved example; `make_markings.py` turned the old hand-coded masks
  into `the_scream.zamelody.json`. The new pipeline reproduces the approved notes and frames exactly,
  except the two left-figure tom hits, now found automatically (about 0.05 s earlier/later).
- `assets/` – Anton and Inter fonts (OFL), TimGM6mb SoundFont (GPL-2), with their licence files.

## Decisions made while generalising (for new painting shapes)
- A painting taller than The Scream's proportion is scaled to the same height (2752 px) and centred.
- The text block moves down with a shorter painting, so it always sits just above it.
- A wide painting is lifted so the Shorts buttons cover no more of it than they do of The Scream
  (28%); its bottom edge then fades into the black like the top.
- Long titles shrink a little (not below 190 px), then wrap to two lines.
- "Keep only this colour": an optional hue filter per part (like the hue limits the old Scream masks
  used for the water and the railing).
- The owner asked (Dec 2026) to choose fonts and colours himself, and for a line about the method:
  it sits just under the text block, on the melted top edge of the painting (never in the bottom 20%).
- The owner asked (Dec 2026) for an optional **tempo** (40–120 BPM, default 60 = the approved behaviour),
  saved per painting as `bpm`. The scan stays 4–56 s and the video 60 s; only the beat length changes
  (chords/pad every 2 beats, strokes every half beat, heartbeat every beat). MIDI tempo = that BPM, so MIDI,
  audio and the line stay locked. "✨ Suggest with Claude" only suggests (with a reason); he decides. Notes still
  come only from the colours.
- Per part: **▶** plays a short sample of the chosen instrument on the part's own notes (`/api/sound`), and a
  **volume** slider (0–150 %, saved as `volume`; scales the part in the preview mix, and MIDI CC7 in the stem).
- Dark parts (heartbeat, drum hits) can choose a **drum sound** (`instruments.DRUMS`: kick, floor tom, bongos,
  hand clap...; GM drum keys, channel 10). Still no pitched note. 'drums' = the approved sound (36/35, 41/43).
- **Mixer** (step 3, after the preview): the page plays the WAV stems together with Web Audio, one gain per
  track (levels from `work/levels.json`), so volume changes are heard live; they are saved as the parts' `volume`.
  Stems are rendered at volume 100 (for the owner's production); the volume only scales them in the mix.
- Style option **"Big text at the top"** (`heading`: 'title' = approved default, or 'footer'): the owner may put
  the method line in the title's place (same font/size rules); the gold line then reads "Title · Artist · Year"
  and the bottom line is not shown twice.
- **YouTube title** (step 4, above the description; also shown in step 3 after the preview): saved as `yt_title`
  and written to `title.txt`. Empty = "What does [Artist]'s [Title] sound like? [emoji]🎧". "✨ Title + description
  with Claude" also suggests a title (≤ 70 chars, names the painting, honest, no hashtags); he can change it.
- The app looks for a new version as soon as the page opens (then every 15 min).
- Before a preview/export job the page saves everything still waiting (parts, style, tempo, title). After an
  export the settings' fingerprint goes in `work/video_fp.txt`; step 4 warns "the video below is the old one"
  when anything that changes the video was edited since.
- The mixer comes back with the saved volumes when a painting is reopened (`/api/mixer`, if the last preview's stems
  still match the parts). 1.5 s after a slider stops, the volumes are saved and `preview_mix.wav` is rebuilt from the
  stems (`/api/remix`, `render_audio.remix`, same result as a full render), so the preview music has the mix too.
- Role **"White / grey area → soft rhythm"** (`white`, filter: no hue and brightness > 0.55): for clouds, snow, ice.
  White has no colour, so no note: a soft hit (maracas/shaker, GM 70) every half beat, louder with more white in the
  strip. Made for The Blue Marble (Apollo 17 photo, NASA, public domain), where 73% of the Earth is white.
- **Scan: 360° radar** (owner, Dec 2026; the "space mode" idea, scan part only). Saved as `scan: 'radar'`
  (default 'line' = approved). The line starts at 12 o'clock and turns clockwise once around the picture's centre in
  4-56 s; compose uses the angle of each pixel instead of its x (`compose.angle_map`), the video draws a line from the
  centre that stops where the marked parts end, and the glow follows it. Notes still come only from the colours.
- **Space sounds** (owner, Dec 2026, inspired by NASA/Chandra sonifications: struck sounds for points of light,
  soft sounds for clouds, one instrument family per layer): added xylophone 13, brass section 61, pure tone 79,
  space pad 88, crystal 98, and drum sounds triangle (81/80) and bell cymbal (53). Notes still come only from colours.

## Part 2: "Whole painting" mode (owner, Dec 2026)
The owner's second brief. Chosen per painting in step 1 ("How the painting plays"), saved as `mode: 'whole'`
(no `mode` = the scan line above, unchanged). Settings in `whole` (`style` ensemble|piano, `groups` auto|3-6,
`soft` 0|1|2, `names`, `volume`). Code: `src/whole.py` (groups, instrument formula, harmony filter, music, report),
`src/render_whole.py` (the video), routes `/api/mode`, `/api/whole`, `/api/whole_map`, `/api/whole_name`.
- No scan line; the painting never moves. Coloured pixels = S > 0.2 (0.15 / 0.12 for soft, faded paintings) and
  V > 0.18, split by hue (circular k-means) into 4-5 groups; all colourless pixels = one more group (white if its
  mean V >= 0.5, else black). Notes = each group's 3 most common formula notes (formula unchanged).
- Instrument from warm (hue < 65° or > 300°) / vivid (S >= 0.45) / light (V >= 0.5), the owner's table; the biggest
  group in a cell gets the 1st choice. Velocity = 30 + 97·S·(0.5 + 0.5·V); mix level ∝ √area (drum × 0.45).
  Rhythm by brushstroke texture (mean Sobel of the blurred luminance): busiest 8ths, next two quarters, then halves,
  calmest whole notes.
- **Harmony filter (only in this mode, the owner's rule):** the colours choose a major key (area-weighted pitch
  classes; prefer a key whose main chord holds the biggest colour's note); each group's main note snaps to the
  chord (least-used chord note on a tie), the darkest colour is the bass (root or 5th); held notes stay in the chord,
  fast notes in the scale; at most a whole tone; if two notes become one, the next formula note is used. Every move
  is listed in the step-2 panel and the report. Octave by brightness: darkest 2 ... brightest 5.
- White = every note (all colour groups' two main notes, octave 5, rolled 0.07 s, every 4 s, vel ~40);
  black = silence (piano) or a soft low drum (ensemble). Piano mode: every group on GM 0, labels bass / left hand /
  right hand / high notes, notes ring (max(step × 1.3, 0.6 s)).
- Music 2-58 s, silent by 59.5 s; quiet start, peak ~40 s (velocity), ±4 random (seeded); 16 s swells as CC11,
  neighbours in pitch half a cycle apart. GeneralUser GS (`assets/GeneralUser-GS.sf2`) for this mode only.
- Glow from each group's real audio (stems): 0.25·level + 0.9·attack (attack = level − its last 0.6 s average),
  strength (0.18 + 0.5·vel/127)·(1 − 0.7·min(area/0.4, 1)); pixel × (1 + glow), capped at 246 (never white),
  plus a faint halo in the group colour; masks blurred (σ 3 px) so JPEG blocks never show.
- Layout: portrait bottom-aligned, 340 px top fade; landscape bottom ~560 px above the frame bottom, fades 190/150.
  The sentence ("… plays at once." / "… plays one piano.") stays until 57 s; legend 0-20 s; NOW PLAYING with live
  level bars from 20 s; the end question after 57 s. Video bitrate stays 40 Mbps (the brief says CRF 17, but the
  owner asked earlier for real 4K bitrate; CRF 17 gave ~2 Mbps).
- Exports also `midi.zip` and `audio.zip`; title "[Artist]'s [Painting], Turned Into Music [emoji] #Shorts" and the
  short description. "Import my music" (both modes): checks it starts with the music (2 s here, 4 s in scan mode) and
  is 60 s, then two-pass loudnorm to −14 LUFS / TP −1.5 dB, video stream copied.
- Like part 1 (owner, Dec 2026): per colour group in step 2 a **▶** sample (`/api/whole_sound`, GeneralUser GS, white =
  a rolled chord), a **volume** slider (shared with the mixer, `whole.volume`) and an optional **own instrument**
  (`whole.instr`; default = the formula's table; black: a drum sound from `instruments.DRUMS`). "✨ Title + description
  with Claude" suggests the title only here (≤ 70 chars, one emoji, ends with #Shorts); the description stays his template.
  The look of the video (background, fonts, colours) works as in part 1; the method line options do not apply.
- On a phone (and on click on a computer), tapping a colour group row shows only its pixels on the small painting
  (tap again = whole painting); on a phone the small painting stays pinned at the top while scrolling.

## The opening that explains the idea (owner, Dec 2026)
The owner: "people don't understand what we are doing". Plan with mock-ups: the artifact "Making Zamelody clear".
Code: `src/intro.py` (`IntroRenderer` wraps either mode's renderer). Per painting `intro: true` (step 1 checkbox
"Start with the explanation"; on for new paintings; off = the approved video exactly, The Scream MIDI byte-identical).
- 0-1.5 s "THIS PAINTING / PLAYS ITSELF" + "Every colour you see is a note you hear." + a SOUND ON badge; the painting's
  most common formula note plays softly at 0.15 s (sound from the start: the owner agreed to the new opening).
- 1.5-4.3 s "LIGHT VIBRATES TOO" / "We lay the rainbow across the 88 piano keys." Keys coloured by the wavelength the
  formula gives them: 780 nm = A0 (key 1), 530 nm = middle C, 380 nm = C8 (key 88); a run up every third key.
- 4.3-8 s "WARM COLOURS SOUND LOW / COOL COLOURS SOUND HIGH": the densest vivid warm patch and cool patch (hue 150-250)
  inside the safe area (below the melted edge, circle above the bottom 20%); circle + "this yellow · nm · THz · note",
  line to its key, each note alone (formula note of the patch's average colour). No cool patch, or not higher: one colour.
- Music then starts at 8 s: scan line 8-56 s (compose T0), whole painting 8-58 s; video stays 60 s. 0.5 s cross-fade.
- Audio: extra stem/MIDI `0_intro_piano` (GeneralUser GS piano), level = 0.8 x the music's RMS (10-50 s); not on the
  mixer; kept in remix. report.txt lists the opening; whole mode notes that the harmony filter/brightness octave may
  play those colours differently after 8 s. "Import my music" expects the music to start right away with the opening.
- Test frames with the opening: 0.5, 3, 6.9, 24, 45, 58 s (captions follow the file names).
- Also with the opening on (owner, Dec 2026, "something is still missing"):
  - Scan line: a label rides the line from 8 s: a ring at the height of the loudest pitched part's pixels with the
    sounding note (same filtered part mask, same pitch class, a thin strip at the line), and "587 nm → C3" with the
    colour dot; new text every 0.5 s, the height glides. Not for the radar or 'whole painting' (NOW PLAYING shows it).
  - 'Whole painting': every note keeps its formula note's octave (nearest after the harmony filter's small move,
    never below C2) instead of the brightness octave, so warm really sounds low and blue high, as the opening says.
  - End: "Watch it again and follow one colour." (gold) under "Which painting should I / turn into music next?".
  - Default title "Every colour in [Title] is a piano key [emoji]🎹" (then "[Title]: every colour is a piano key …",
    max 70; + " #Shorts" in whole mode); description starts with "Light is a wave. We lay the rainbow across the 88
    piano keys (red = lowest, violet = highest), so every colour in this painting plays its own note."; the Claude
    title prompt asks for a title that states the idea. Off = all of this off (approved behaviour).
- **"All instruments together"** (owner, Dec 2026: "play all instruments at the same time", in the video), 'whole
  painting' option in step 2, saved as `whole.together`: every colour group plays on the same beat, a new note every
  2 s held until the next (legato, no rests); white stays the rolled chord every 4 s; black hits with the beat.
  Off = the brushstroke rhythms above.
- **The piano stays** (owner, Dec 2026: "keep that piano that shows all the colours used in the painting"): with the
  opening on, from 8 s a small rainbow keyboard (140 px) sits on the melted top edge of the painting (under the method
  line in scan mode; under the text block in 'whole painting'): keys the music uses are bright, the rest faint
  (alpha 70), and each key lights up (white outline, lifted) while its note sounds. Fades in 7.6-8.4 s, out with the end.
- **Honest in 'whole painting'** (Dec 2026, from the plan): if the harmony filter moved the note of a colour the opening
  shows, its label adds "moved to C#3 to fit A major" (gold), and report.txt says so. Scan mode never moves notes.
- **Comment to pin** (plan idea 9): with the opening on, the export writes `pinned_comment.txt` ("How it works: ..."; whole
  mode also says how many notes were moved into the key) and step 4 shows it with a Copy button.

