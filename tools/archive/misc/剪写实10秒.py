# -*- coding: utf-8 -*-
"""剪写实风 10 秒版。"""
import glob
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
SRC = BASE / '风格剧情测试'
OUT_DIR = BASE / '成片交付'

FFMPEG = shutil.which('ffmpeg')
FFPROBE = None
if not FFMPEG:
    cands = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)
    if cands:
        FFMPEG = cands[0]
if FFMPEG:
    p = Path(FFMPEG).parent / 'ffprobe.exe'
    if p.exists():
        FFPROBE = str(p)

V1 = SRC / '写实_01_柜台.mp4'
V2 = SRC / '写实_02_男人进门.mp4'
V3 = SRC / '写实_03_纸条.mp4'

for v in (V1, V2, V3):
    if not v.exists():
        print("❌ 缺视频:", v.name)
        sys.exit(1)

OUT_DIR.mkdir(exist_ok=True)

# 3 + 3.5 + 3.5 = 10 秒
CUTS = [
    (V1, 0.0, 3.0, '镜01 柜台'),
    (V2, 0.0, 3.5, '镜02 男人进门'),
    (V3, 0.0, 3.5, '镜03 纸条'),
]

print("=" * 70)
print("剪写实风 10 秒")
print("=" * 70)
print()
for v, start, dur, desc in CUTS:
    print("  %-14s %4.1fs → +%.1fs   %s" % (v.stem, start, dur, desc))
print()

parts = []
for i, (v, start, dur, _) in enumerate(CUTS):
    parts.append("[%d:v]trim=%.3f:%.3f,setpts=PTS-STARTPTS[v%d]"
                 % (i, start, start + dur, i))
    parts.append("[%d:a]atrim=%.3f:%.3f,asetpts=PTS-STARTPTS[a%d]"
                 % (i, start, start + dur, i))

fs = ';'.join(parts)
concat_in = ''.join('[v%d][a%d]' % (i, i) for i in range(len(CUTS)))
fs += ';' + concat_in + 'concat=n=%d:v=1:a=1[vout][aout]' % len(CUTS)

out = OUT_DIR / '写实_便利店_10秒.mp4'
if out.exists():
    out.unlink()

cmd = [FFMPEG, '-y']
for v, _, _, _ in CUTS:
    cmd.extend(['-i', str(v)])
cmd.extend([
    '-filter_complex', fs,
    '-map', '[vout]', '-map', '[aout]',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '19',
    '-c:a', 'aac', '-b:a', '192k',
    str(out),
])

print("编码中...")
r = subprocess.run(cmd, capture_output=True, timeout=900)

if r.returncode != 0:
    print("❌ 失败:")
    print(r.stderr.decode('utf-8', 'replace')[-1500:])
    sys.exit(1)

print("✅ %.1f MB" % (out.stat().st_size / 1e6))
print()

if FFPROBE:
    r2 = subprocess.run(
        [FFPROBE, '-v', 'error',
         '-show_entries', 'format=duration,size',
         '-of', 'json', str(out)],
        capture_output=True, timeout=30)
    print(r2.stdout.decode('utf-8', 'replace'))

print("输出:", out)
