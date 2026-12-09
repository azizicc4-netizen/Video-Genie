# Zamelody Art-to-Music

Turns a painting into music from its real colours, and makes a 4K vertical YouTube Short of it.
`CLAUDE.md` has the full brief (the formula and the approved style).

## Start the app (Windows)
1. Install **Python 3.12** (not 3.13 or newer: the sound library has no Windows build for those yet)
   from https://www.python.org/downloads/release/python-31210/ and tick **"Add python.exe to PATH"**.
   If it is missing, `Zamelody.bat` tries to install it for you.
2. Double-click **`Zamelody.bat`**.
   The first time, it sets itself up (a few minutes, needs internet). After that it starts in seconds.
3. The app opens in your browser. **Keep the black window open** while you work; close it to quit.

ffmpeg (for audio and video) is installed with the app. If it is ever missing, the app tells you what to do.

## Use it
1. **Painting**: choose the image, type title, artist, year, museum. (Or open the example, *The Scream*.)
   Use an image at least 1500 px wide; for small images, enlarge them first with Upscayl.
   **How the painting plays**: *Scan line* (you mark the parts, a line plays them) or *Whole painting*
   (the colour groups are found for you and all play at once; no line). In *Whole painting*, step 2 is
   **Colour groups**: choose 🎻 Ensemble or 🎹 Piano, how many groups, and "soft" for faded paintings (Monet,
   Turner); name the groups (or ✨ let Claude). Instruments, rhythm and the harmony filter come from the
   colours; every moved note is listed.
2. **Mark the parts** (scan line mode): *+ Add part*, give it a name (Sky, Water, Face...), a role and an instrument,
   then brush over it on the painting. On the right you see its colour and the notes the formula gives.
   - **✨ What is this?** (or **✨ Name all**): Claude looks at what you marked and names it. Needs an
     Anthropic API key (console.anthropic.com → API Keys), asked once; a few cents per painting.
   - **🎨 Same colour everywhere**: click a colour and every pixel of that colour in the whole painting is
     selected, even far apart (Alt+click removes it). The **Match** slider sets how close the colour must be.
   - **Keep only this colour** (🎯 Pick): for stars, a railing, flowers... brush roughly, then click the
     colour to keep. Tick *Only what makes notes* to see exactly which pixels play.
   - **▶** next to the instrument: hear that instrument play this part's own notes. **🔊 Volume**: make a
     part louder or softer (0–150 %) in the preview mix and the video; the MIDI gets the same volume.
   - **Face / focal object**: set the ✦ accent point (e.g. the open mouth).
   - **Dark figures**: role *heartbeat* or *drum hits*. Black has no colour, so no note. Choose its drum
     sound in *Instrument* (kick, floor tom, bongos, hand clap...); it stays a drum without a note.
   - Parts with the same name become one track. Everything is saved automatically.
3. **Preview** (*Scan*: left → right, or a ⟳ 360° radar for round pictures such as planets; the YouTube title and description are shown here too; **✨ Title + description with Claude**
   suggests a title and writes the honest sentence): after *Make preview*, the **🎚 Mixer** has one slider per instrument: press *Play with these
   volumes* and move them while it plays. The volumes are saved and used by the export. **Tempo** (usual 60 BPM; 40–120). **✨ Suggest with Claude** looks at the painting's mood
   and suggests a tempo with a short reason; you choose *Use it* or *No, keep mine*. The line still takes
   52 s; only the beat changes. Then choose the look of the video (background colour, fonts and text colours, and a line
   about the method), with a live sample. Then 6 test frames, the preview music, and a report of what the
   formula did (about 15 s).
4. **Export**: MIDI stems, WAV stems, preview mix, the 4K Short, `description.txt`, `report.txt`,
   all in one folder per painting (`Zamelody Projects\<title>`). The video takes a few minutes.
   When your own music is ready, *Put my music on the video* swaps the sound (seconds, no re-render).

## A single .exe (optional)
After running `Zamelody.bat` once, double-click `build_exe.bat`. It makes `dist\Zamelody\Zamelody.exe`:
copy the whole `dist\Zamelody` folder to any Windows PC; no Python needed there.

## Command line (optional)
```
pip install -r requirements.txt
pip install --no-deps tinysoundfont
cd src
python app.py                                   the app
python run_all.py test                          The Scream: notes, audio, 6 preview frames
python run_all.py                               The Scream: everything + the 4K video
python run_all.py "..\Zamelody Projects\x\x.zamelody.json" [test]     any painting
```

## Updates
The app checks for a new version by itself. When one is ready, a green bar appears at the top:
click **Update now**. The app restarts by itself; your paintings in `Zamelody Projects` are kept.

## On your phone
Click **📱 Phone** (top right) and scan the QR code with your phone. The phone must be on the same Wi-Fi,
and the computer must stay on with the black window open (it does the work). If Windows asks to allow
access, click **Allow**.
