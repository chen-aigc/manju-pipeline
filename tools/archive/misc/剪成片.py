# -*- coding: utf-8 -*-
"""剪辑成片：21 段视频 + 台词旁白混音。

步骤：
    1. 拼接 21 段视频 → 84 秒无声视频
    2. 混音 14 条音频到时间轴 → 84 秒音轨
    3. 合并 → 成片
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
if not FFMPEG:
    cands = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)
    if cands:
        FFMPEG = cands[0]

# ffprobe 在同目录
FFPROBE = None
if FFMPEG:
    p = Path(FFMPEG).parent / 'ffprobe.exe'
    if p.exists():
        FFPROBE = str(p)

print("=" * 74)
print("剪辑成片")
print("=" * 74)
print()
print("ffmpeg:", FFMPEG[:70])
print()

# ================================================================
# 1. 拼接视频
# ================================================================
videos = sorted(VIDEO_DIR.glob('shot_*.mp4'))
print("找到 %d 段视频" % len(videos))

if len(videos) < 21:
    print("⚠️ 只有 %d 段，缺 %d 段" % (len(videos), 21 - len(videos)))

# 检查每段时长
print()
print("各段时长:")
total_dur = 0
durs = {}
for v in videos:
    r = subprocess.run(
        [FFPROBE, '-v', 'error',
         '-show_entries', 'format=duration',
         '-of', 'default=nw=1:nk=1', str(v)],
        capture_output=True, text=True, timeout=30)
    try:
        d = float(r.stdout.strip())
    except Exception:
        d = 0
    durs[v.stem] = d
    total_dur += d
    print("  %-14s %.2f 秒" % (v.name, d))

print("  %-14s %.2f 秒" % ("合计", total_dur))
print()

# concat 列表
list_file = BASE / '_concat_list.txt'
lines = []
for v in videos:
    p = str(v).replace('\\', '/')
    lines.append("file '%s'" % p)
list_file.write_text('\n'.join(lines), encoding='utf-8')

concat_out = PROJ / '_video_only.mp4'
print("拼接中...")
r = subprocess.run([
    FFMPEG, '-y', '-f', 'concat', '-safe', '0',
    '-i', str(list_file), '-c', 'copy', str(concat_out),
], capture_output=True, text=True, timeout=600)

if r.returncode != 0:
    print("❌ 拼接失败:")
    print(r.stderr[-1500:])
    sys.exit(1)

print("✅ 视频轨: %.1f MB  %.2f 秒"
      % (concat_out.stat().st_size / 1e6, total_dur))
print()

# ================================================================
# 2. 混音
# ================================================================
print("=" * 74)
print("混音")
print("=" * 74)
print()

# 读时间轴
timeline_file = BASE / '_timeline_full.json'
if not timeline_file.exists():
    print("❌ 时间轴不存在，请先运行 完整时间轴.py")
    sys.exit(1)

timeline = json.loads(timeline_file.read_text(encoding='utf-8'))
print("音频条目: %d" % len(timeline))
print()

media_dir = BASE / '_mix_media'
media_dir.mkdir(exist_ok=True)

inputs = []
filters = []
mix_ins = []

for i, t in enumerate(timeline):
    src = Path(t['file'])
    if not src.exists():
        print("  ⚠️ 跳过不存在的文件:", src)
        continue

    dst = media_dir / ('a%02d.mp3' % i)
    shutil.copy2(src, dst)
    inputs.extend(['-i', str(dst)])

    delay_ms = int(t['start'] * 1000)
    # 旁白音量稍小（背景叙事），台词正常
    vol = 0.85 if t['type'] == '旁白' else 1.0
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
r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

if r.returncode != 0:
    print("❌ 混音失败:")
    print(r.stderr[-2000:])
    sys.exit(1)

print("✅ 音轨: %.1f KB" % (voice_out.stat().st_size / 1024))
print()

# ================================================================
# 3. 合并
# ================================================================
print("=" * 74)
print("合并成片")
print("=" * 74)
print()

OUTPUT = PROJ / '断剑月白_第一章_雪夜.mp4'

cmd = [
    FFMPEG, '-y',
    '-i', str(concat_out),
    '-i', str(voice_out),
    '-c:v', 'copy',
    '-c:a', 'aac',
    '-b:a', '192k',
    '-shortest',
    str(OUTPUT),
]

print("合并视频 + 音轨...")
r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

if r.returncode != 0:
    print("❌ 合并失败:")
    print(r.stderr[-2000:])
    sys.exit(1)

print("✅ 成片: %s" % OUTPUT.name)
print("   大小: %.1f MB" % (OUTPUT.stat().st_size / 1e6))

# 最终信息
r = subprocess.run(
    [FFPROBE, '-v', 'error',
     '-show_entries', 'format=duration,size,bit_rate:stream=width,height,r_frame_rate,codec_name',
     '-of', 'json', str(OUTPUT)],
    capture_output=True, text=True, timeout=30)

print()
print("=" * 74)
print("成片信息")
print("=" * 74)
print()
print(r.stdout)
