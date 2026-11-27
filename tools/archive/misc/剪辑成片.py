# -*- coding: utf-8 -*-
"""把 21 段视频 + 配音 + 字幕剪成成片。

输入：
    videos_v2/shot_01.mp4 ... shot_21.mp4
    _tts_管线验证2/*.mp3  （配音）

输出：
    断剑月白_第一章_雪夜.mp4
"""
import json
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001')
VIDEO_DIR = BASE / 'videos_v2'
OUT_DIR = BASE
OUTPUT = OUT_DIR / '断剑月白_第一章_雪夜.mp4'

# 找 ffmpeg
import glob
import shutil

FFMPEG = shutil.which('ffmpeg')
if not FFMPEG:
    cands = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)
    if cands:
        FFMPEG = cands[0]

if not FFMPEG:
    print("❌ 找不到 ffmpeg")
    sys.exit(1)

print("=" * 70)
print("剪辑成片")
print("=" * 70)
print()
print("ffmpeg:", FFMPEG)
print("视频目录:", VIDEO_DIR)
print()

# 检查视频
videos = sorted(VIDEO_DIR.glob('shot_*.mp4'))
print("找到 %d 个视频:" % len(videos))
for v in videos:
    print("  %-16s %.1f MB" % (v.name, v.stat().st_size / 1e6))
print()

if not videos:
    print("❌ 没有视频")
    sys.exit(1)

# ================================================================
# 1. 拼接视频
# ================================================================
print("=" * 70)
print("1. 拼接视频")
print("=" * 70)
print()

# 写 concat 列表
list_file = BASE / '_concat.txt'
lines = []
for v in videos:
    # ffmpeg concat 需要转义路径
    p = str(v).replace('\\', '/')
    lines.append("file '%s'" % p)

list_file.write_text('\n'.join(lines), encoding='utf-8')

# 用 concat demuxer 拼接（所有视频参数相同，可以 stream copy）
concat_out = BASE / '_concat.mp4'
cmd = [
    FFMPEG, '-y',
    '-f', 'concat',
    '-safe', '0',
    '-i', str(list_file),
    '-c', 'copy',
    str(concat_out),
]

print("拼接 %d 段视频..." % len(videos))
result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

if result.returncode != 0:
    print("❌ 拼接失败:")
    print(result.stderr[-2000:])
    sys.exit(1)

print("✅ 拼接完成:", concat_out.name,
      "%.1f MB" % (concat_out.stat().st_size / 1e6))

# 查时长
probe_cmd = [FFMPEG.replace('ffmpeg', 'ffprobe'), '-v', 'error',
             '-show_entries', 'format=duration',
             '-of', 'default=nw=1:nk=1', str(concat_out)]

try:
    probe = subprocess.run(probe_cmd, capture_output=True, text=True,
                           timeout=30)
    dur = float(probe.stdout.strip())
    print("时长: %.2f 秒 (%.1f 分钟)" % (dur, dur / 60))
except Exception as e:
    print("时长探测失败:", e)
    dur = 0

print()

# ================================================================
# 2. 检查配音
# ================================================================
print("=" * 70)
print("2. 配音")
print("=" * 70)
print()

TTS_DIR = Path(r'D:\deepseek文件区\manju\_tts_管线验证2')
tts_files = sorted(TTS_DIR.glob('*.mp3')) if TTS_DIR.exists() else []

print("找到 %d 个配音文件" % len(tts_files))

if tts_files:
    for f in tts_files[:5]:
        print("  %-30s %.1f KB" % (f.name, f.stat().st_size / 1024))
    if len(tts_files) > 5:
        print("  ... 共 %d 个" % len(tts_files))
else:
    print("  ⚠️ 没有配音，成片将无声")

print()

# ================================================================
# 3. 合并配音（按顺序拼接）
# ================================================================
voice_track = None

if tts_files:
    print("=" * 70)
    print("3. 合并配音")
    print("=" * 70)
    print()

    voice_list = BASE / '_voice_concat.txt'
    vlines = []
    for f in tts_files:
        p = str(f).replace('\\', '/')
        vlines.append("file '%s'" % p)
    voice_list.write_text('\n'.join(vlines), encoding='utf-8')

    voice_track = BASE / '_voice.mp3'
    cmd = [
        FFMPEG, '-y',
        '-f', 'concat',
        '-safe', '0',
        '-i', str(voice_list),
        '-c', 'copy',
        str(voice_track),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

    if result.returncode == 0:
        print("✅ 配音合并:", voice_track.name,
              "%.1f KB" % (voice_track.stat().st_size / 1024))

        # 查时长
        probe_cmd = [FFMPEG.replace('ffmpeg', 'ffprobe'), '-v', 'error',
                     '-show_entries', 'format=duration',
                     '-of', 'default=nw=1:nk=1', str(voice_track)]
        try:
            probe = subprocess.run(probe_cmd, capture_output=True,
                                   text=True, timeout=30)
            vdur = float(probe.stdout.strip())
            print("配音时长: %.2f 秒" % vdur)
        except Exception:
            vdur = 0
    else:
        print("❌ 配音合并失败")
        print(result.stderr[-1000:])
        voice_track = None

    print()

# ================================================================
# 4. 合成成片
# ================================================================
print("=" * 70)
print("4. 合成成片")
print("=" * 70)
print()

if voice_track:
    # 混音：视频 + 配音
    cmd = [
        FFMPEG, '-y',
        '-i', str(concat_out),
        '-i', str(voice_track),
        '-c:v', 'copy',
        '-c:a', 'aac',
        '-b:a', '192k',
        '-shortest',
        str(OUTPUT),
    ]
    print("合并视频 + 配音...")
else:
    # 只有视频
    cmd = [
        FFMPEG, '-y',
        '-i', str(concat_out),
        '-c', 'copy',
        str(OUTPUT),
    ]
    print("只合成视频（无配音）...")

result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

if result.returncode == 0:
    print("✅ 成片生成:", OUTPUT.name)
    print("   大小: %.1f MB" % (OUTPUT.stat().st_size / 1e6))
else:
    print("❌ 合成失败:")
    print(result.stderr[-2000:])
    sys.exit(1)

print()
print("=" * 70)
print("完成")
print("=" * 70)
print()
print("成片:", OUTPUT)
