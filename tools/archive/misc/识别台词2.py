# -*- coding: utf-8 -*-
"""用 faster-whisper 识别台词。

绕开 av 库的兼容性问题：
    先用 ffmpeg 提取成 16kHz 单声道 WAV，
    再把 numpy 数组喂给 whisper。
"""
import glob
import json
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

import os

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'

VIDEO = Path(r'C:\Users\ASUS\Desktop\11月20日.mp4')
BASE = Path(r'D:\deepseek文件区\manju')
WAV = BASE / '_whisper_audio.wav'

FFMPEG = shutil.which('ffmpeg')
if not FFMPEG:
    FFMPEG = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)[0]

print("=" * 74)
print("语音识别")
print("=" * 74)
print()
print("视频:", VIDEO.name)
print()

# ================================================================
# 1. 提取音频
# ================================================================
print("[1/3] 提取音频...")
cmd = [
    FFMPEG, '-y',
    '-i', str(VIDEO),
    '-vn', '-ac', '1', '-ar', '16000',
    '-acodec', 'pcm_s16le',
    str(WAV),
]
r = subprocess.run(cmd, capture_output=True, timeout=300)

if r.returncode != 0:
    print("❌ 提取失败")
    sys.exit(1)

print("  ✅ %.1f MB" % (WAV.stat().st_size / 1e6))
print()

# ================================================================
# 2. 读 WAV 成 numpy 数组
# ================================================================
print("[2/3] 读取音频...")

import numpy as np

with wave.open(str(WAV), 'rb') as w:
    n_channels = w.getnchannels()
    sampwidth = w.getsampwidth()
    framerate = w.getframerate()
    n_frames = w.getnframes()
    raw = w.readframes(n_frames)

print("  %d Hz  %d 声道  %d 位  %.1f 秒"
      % (framerate, n_channels, sampwidth * 8, n_frames / framerate))

# 转 float32 [-1, 1]
audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
print("  数组: %d 个采样点" % len(audio))
print()

# ================================================================
# 3. 识别
# ================================================================
print("[3/3] 识别中...")

from faster_whisper import WhisperModel

t0 = time.time()
model = WhisperModel(
    "small",
    device="cpu",
    compute_type="int8",
    download_root=str(BASE / '_whisper_models'),
)
print("  模型加载 %.0f 秒" % (time.time() - t0))

t0 = time.time()
segments, info = model.transcribe(
    audio,
    language="zh",
    beam_size=5,
    vad_filter=True,
    vad_parameters=dict(min_silence_duration_ms=500),
)

print("  语言: %s (%.2f)" % (info.language, info.language_probability))

results = []
for seg in segments:
    results.append({
        'start': round(seg.start, 2),
        'end': round(seg.end, 2),
        'text': seg.text.strip(),
    })

print("  ✅ 识别完成 %.0f 秒" % (time.time() - t0))
print()

# ================================================================
# 结果
# ================================================================
print("=" * 74)
print("识别结果（%d 段）" % len(results))
print("=" * 74)
print()
print("  %-8s %-8s %s" % ('开始', '结束', '文本'))
print("  " + "-" * 68)

for r in results:
    print("  %6.2fs  %6.2fs  %s" % (r['start'], r['end'], r['text']))

print()

# 保存
out = BASE / '_whisper_raw.json'
out.write_text(json.dumps(results, ensure_ascii=False, indent=2),
               encoding='utf-8')
print("结果已保存:", out)

# 清理
try:
    WAV.unlink()
except Exception:
    pass
