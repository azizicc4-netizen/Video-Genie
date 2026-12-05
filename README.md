# Zamelody Art-to-Music

Turns a painting into music from its real colours, and makes a 4K vertical YouTube Short of it.
`CLAUDE.md` has the full brief.

## Start with Claude Code
1. Unzip this folder somewhere on your PC, for example `Documents\zamelody-art-to-music`.
2. Open the Claude desktop app, go to the **Code** tab, and choose this folder.
3. Paste this as your first message:

   > Read CLAUDE.md. First set this project up on my Windows PC: install Python packages from
   > requirements.txt, make sure ffmpeg works, and run `src/run_all.py test` to show me it works on
   > The Scream. Then build the app described in CLAUDE.md, step by step, and test each step.

## Run the current pipeline yourself (optional)
```
pip install -r requirements.txt
cd src
python run_all.py test     (quick: 6 preview frames)
python run_all.py          (full 4K video, about 6 minutes)
```
Results go to `output/the_scream/`. You also need ffmpeg installed.
