# PyInstaller recipe: build with build_exe.bat (Windows) -> dist/Zamelody/Zamelody.exe
from PyInstaller.utils.hooks import collect_all, collect_data_files

datas = [('src/web', 'web'), ('assets', 'assets'),
         ('examples/the_scream/the_scream.jpg', 'examples/the_scream'),
         ('examples/the_scream/the_scream.zamelody.json', 'examples/the_scream')]
binaries, hidden = [], []
for pkg in ('colour', 'imageio_ffmpeg', 'tinysoundfont'):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h

a = Analysis(['src/app.py'], pathex=['src'], binaries=binaries, datas=datas,
             hiddenimports=hidden + ['scipy.ndimage', 'scipy.io.wavfile'],
             excludes=['matplotlib', 'tkinter', 'IPython', 'pytest', 'pyaudio'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Zamelody', console=True,
          icon=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='Zamelody', upx=False)
