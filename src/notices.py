import os,sys,sysconfig,shutil,subprocess
from pathlib import Path
from importlib import metadata
d=Path('staging/画迹.app/Contents/Resources/Notices')
d.mkdir(exist_ok=True)
for pkg in ['numpy','scipy','scikit-image','opencv-python','pillow','imageio','lazy-loader','networkx','tifffile','packaging','PyInstaller','imageio-ffmpeg']:
    m=metadata.distribution(pkg)
    for f in (m.files or []):
        if '.dist-info/' in str(f) and f.name.lower().startswith(('license','copying','notice')):
            shutil.copyfile(m.locate_file(f),d/(pkg+'-'+m.version+'-'+f.name))
shutil.copyfile(Path(sysconfig.get_path('stdlib'))/'LICENSE.txt',d/'Python-LICENSE.txt')
for a in Path('/opt/homebrew/opt/ffmpeg').glob('COPYING.*'):
    shutil.copyfile(a,d/a.name)
ff=d.parent/'Engine/ffmpeg'
origin='External FFmpeg executable.' if os.getenv('HUAJI_FFMPEG') else 'FFmpeg executable bundled via imageio-ffmpeg.'
(d/'FFmpeg.txt').write_text(origin+'\n'+subprocess.check_output([str(ff),'-version'],text=True)+subprocess.check_output([str(ff),'-L'],text=True,stderr=subprocess.STDOUT))
