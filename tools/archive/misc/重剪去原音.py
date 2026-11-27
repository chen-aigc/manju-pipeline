# -*- coding: utf-8 -*-
"""重新拼接：去掉原始视频音频，只保留配音。

问题：Seedance 生成的视频自带音频流，混在一起盖住了配音。
解决：拼接时用 -an 去掉所有原始音频。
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
VIDEO_DIR = PROJ / 'videos_v2'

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

print("ffmpeg:", FFMPEG[:70])
print()

# ================================================================
# 1. 拼接视频（去音频）
# ================================================================
videos = sorted(VIDEO_DIR.glob('shot_*.mp4'))
print("视频: %d 段" % len(videos))

list_file = PROJ / '_concat_noaudio.txt'
lines = []
for v in videos:
    p = str(v).replace('\\', '/')
    lines.append("file '%s'" % p)
# ffmpeg concat demuxer 需要 UTF-8 无 BOM
list_file.write_text('\n'.join(lines) + '\n', encoding='utf-8')

print("列表文件: %s (%d 行)" % (list_file.name, len(lines)))
print()

noaudio = PROJ / '_video_noaudio.mp4'

cmd = [FFMPEG, '-y', '-f', 'concat', '-safe', '0',
       '-i', str(list_file), '-an', '-c:v', 'copy', str(noaudio)]

print("拼接中...")
r = subprocess.run(cmd, capture_output=True, timeout=600)

if r.returncode != 0:
    err = r.stderr.decode('utf-8', 'replace')
    print("❌ 失败:")
    print(err[-1500:])
    sys.exit(1)

print("✅ 无声视频: %.1f MB" % (noaudio.stat().st_size / 1e6))

# 验证
r2 = subprocess.run(
    [FFPROBE, '-v', 'error', '-show_entries', 'stream=codec_type,codec_name',
     '-of', 'csv=p=0', str(noaudio)],
    capture_output=True, timeout=30)
print("  流:", r2.stdout.decode('utf-8', 'replace').strip())
print()

# ================================================================
# 2. 生成配音音轨
# ================================================================
print("=" * 74)
print("生成配音音轨")
print("=" * 74)
print()

timeline_file = BASE / '_timeline_full.json'
timeline = json.loads(timeline_file.read_text(encoding='utf-8'))
print("音频条目: %d" % len(timeline))

media_dir = BASE / '_mix_media'
media_dir.mkdir(exist_ok=True)

inputs = []
filters = []
mix_ins = []

for i, t in enumerate(timeline):
    src = Path(t['file'])
    if not src.exists():
        continue

    dst = media_dir / ('a%02d.mp3' % i)
    shutil.copy2(src, dst)
    inputs.extend(['-i', str(dst)])

    delay_ms = int(t['start'] * 1000)
    vol = 1.0
    filters.append(
        '[%d:a]adelay=%d|%d,volume=%.2f[a%d]'
        % (len(mix_ins), delay_ms, delay_ms, vol, len(mix_ins)))
    mix_ins.append('[a%d]' % len(mix_ins))

n = len(mix_ins)
filter_complex = ';'.join(filters)
filter_complex += (';' + ''.join(mix_ins) +
                   'amix=inputs=%d:duration=longest:normalize=0[mix]' % n)

voice_out = PROJ / '_voice_only.m4a'

cmd = [FFMPEG, '-y']
cmd.extend(inputs)
cmd.extend([
    '-filter_complex', filter_complex,
    '-map', '[mix]',
    '-c:a', 'aac', '-b:a', '192k',
    str(voice_out),
])

print("混音 %d 条音频..." % n)
r = subprocess.run(cmd, capture_output=True, timeout=600)

if r.returncode != 0:
    print("❌ 混音失败:")
    print(r.stderr.decode('utf-8', 'replace')[-1500:])
    sys.exit(1)

print("✅ 音轨: %.1f KB" % (voice_out.stat().st_size / 1024))
print()

# ================================================================
# 3. 合并
# ================================================================
print("=" * 74)
print("合并")
print("=" * 74)
print()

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

print("合并...")
r = subprocess.run(cmd, capture_output=True, timeout=600)

if r.returncode != 0:
    print("❌ 失败:")
    print(r.stderr.decode('utf-8', 'replace')[-1500:])
    sys.exit(1)

print("✅ 成片: %.1f MB" % (OUTPUT.stat().st_size / 1e6))
print()

# ================================================================
# 4. 验证音量
# ================================================================
print("=" * 74)
print("音量检查")
print("=" * 74)
print()

r = subprocess.run(
    [FFMPEG, '-i', str(OUTPUT), '-af', 'volumedetect', '-f', 'null', '-'],
    capture_output=True, timeout=300)

err = r.stderr.decode('utf-8', 'replace')
for line in err.split('\n'):
    if 'mean_volume' in line or 'max_volume' in line:
        print("  ", line.strip())

print()
print("成片:", OUTPUT)
