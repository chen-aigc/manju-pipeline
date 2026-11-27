# -*- coding: utf-8 -*-
"""提升音量：把配音标准化到合适响度。

方法：
    1. amix 时给每条音频提升音量
    2. 最后用 loudnorm 整体标准化到 -16 LUFS
"""
import glob
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
PROJ = BASE / 'projects' / '断剑月白' / 'chapter_001'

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

print("=" * 74)
print("提升音量重建音轨")
print("=" * 74)
print()

timeline = json.loads(
    (BASE / '_timeline_full.json').read_text(encoding='utf-8'))

media_dir = BASE / '_mix_media'
inputs = []
filters = []
mix_ins = []

# 音量增益：台词 +10dB，旁白 +8dB
for i, t in enumerate(timeline):
    src = Path(t['file'])
    if not src.exists():
        continue

    dst = media_dir / ('a%02d.mp3' % i)
    shutil.copy2(src, dst)
    inputs.extend(['-i', str(dst)])

    delay_ms = int(t['start'] * 1000)
    # +10dB 约等于 3.16 倍
    gain = 3.16 if t['type'] != '旁白' else 2.8
    filters.append(
        '[%d:a]adelay=%d|%d,volume=%.2f[a%d]'
        % (len(mix_ins), delay_ms, delay_ms, gain, len(mix_ins)))
    mix_ins.append('[a%d]' % len(mix_ins))

n = len(mix_ins)
filter_complex = ';'.join(filters)
filter_complex += (';' + ''.join(mix_ins) +
                   'amix=inputs=%d:duration=longest:normalize=0,'
                   'loudnorm=I=-16:TP=-1.5:LRA=11[mix]' % n)

voice_out = PROJ / '_voice_loud.m4a'

cmd = [FFMPEG, '-y']
cmd.extend(inputs)
cmd.extend([
    '-filter_complex', filter_complex,
    '-map', '[mix]',
    '-c:a', 'aac', '-b:a', '192k',
    str(voice_out),
])

print("混音 %d 条，增益 +10dB，loudnorm 到 -16 LUFS" % n)
r = subprocess.run(cmd, capture_output=True, timeout=600)

if r.returncode != 0:
    print("❌ 失败:")
    print(r.stderr.decode('utf-8', 'replace')[-2000:])
    sys.exit(1)

print("✅ 音轨: %.1f KB" % (voice_out.stat().st_size / 1024))
print()

# 检查音量
print("=" * 74)
print("音量检查")
print("=" * 74)
print()

r = subprocess.run(
    [FFMPEG, '-i', str(voice_out), '-af', 'volumedetect',
     '-f', 'null', '-'],
    capture_output=True, timeout=300)
err = r.stderr.decode('utf-8', 'replace')
for line in err.split('\n'):
    if 'mean_volume' in line or 'max_volume' in line:
        print("  ", line.strip())

print()
print("=" * 74)
print("合并到成片")
print("=" * 74)
print()

noaudio = PROJ / '_video_noaudio.mp4'
OUTPUT = PROJ / '断剑月白_第一章_雪夜.mp4'

cmd = [
    FFMPEG, '-y',
    '-i', str(noaudio),
    '-i', str(voice_out),
    '-c:v', 'copy',
    '-c:a', 'aac',
    '-b:a', '192k',
    '-map', '0:v:0',
    '-map', '1:a:0',
    '-shortest',
    str(OUTPUT),
]

r = subprocess.run(cmd, capture_output=True, timeout=600)

if r.returncode != 0:
    print("❌ 失败:")
    print(r.stderr.decode('utf-8', 'replace')[-1500:])
    sys.exit(1)

print("✅ 成片: %.1f MB" % (OUTPUT.stat().st_size / 1e6))
print()

# 最终验证
r = subprocess.run(
    [FFMPEG, '-i', str(OUTPUT), '-af', 'volumedetect',
     '-f', 'null', '-'],
    capture_output=True, timeout=300)
err = r.stderr.decode('utf-8', 'replace')
print("成片音量:")
for line in err.split('\n'):
    if 'mean_volume' in line or 'max_volume' in line:
        print("  ", line.strip())

print()
print("成片:", OUTPUT)
