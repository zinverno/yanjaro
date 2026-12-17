"""Rights-free synthetic signals. Test directory only, never included in the installer."""
from pathlib import Path
import subprocess
import sys

folder = Path(sys.argv[1]) / 'Мои записи'
folder.mkdir(parents=True)
cover = folder / 'image.png'
subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=128x128',
                '-frames:v', '1', '-threads', '1', cover], check=True)
for i, ext in enumerate(('mp3', 'flac', 'wav') * 3):
    dest = folder if i < 3 else folder / 'Вторая часть'
    dest.mkdir(exist_ok=True)
    freq = 83 + i * 31
    signal = (f'0.24*sin(2*PI*{freq}*t)*(0.4+0.6*pow(sin({4+i}*t)\\,4))'
              f'+0.1*sin(2*PI*{freq*5}*t+6*sin(3*t))+0.2*sin(377*t)*exp(-17*mod(t\\,0.{i+1}5))')
    args = ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'aevalsrc={signal}:s=44100:d=16']
    if ext != 'wav':
        args += ['-i', cover, '-map', '0:a', '-map', '1:v', '-c:v', 'copy', '-disposition:v', 'attached_pic']
    subprocess.run(args + ['-metadata', f'title=Спектр {i+1}', '-metadata', 'artist=Синтез',
                           '-metadata', 'album=Свет', '-ac', '2', dest / f'Образец {i+1}.{ext}'], check=True)
