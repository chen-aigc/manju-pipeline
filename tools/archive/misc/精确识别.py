# -*- coding: utf-8 -*-
"""精确识别：用 word_timestamps 拿到每个字的时间。"""
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'

VIDEO = Path(r'C:\Users\ASUS\Desktop\11月20日.mp4')
BASE = Path(r'D:\deepseek文件区\manju')
WAV = BASE / '_whisper_audio2.wav'

FFMPEG = shutil.which('ffmpeg')
if not FFMPEG:
    FFMPEG = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)[0]

# 提取
print("提取音频...")
subprocess.run([
    FFMPEG, '-y', '-i', str(VIDEO),
    '-vn', '-ac', '1', '-ar', '16000', '-acodec', 'pcm_s16le', str(WAV),
], capture_output=True, timeout=300)

import numpy as np

with wave.open(str(WAV), 'rb') as w:
    raw = w.readframes(w.getnframes())

audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
print("音频 %.1f 秒" % (len(audio) / 16000))
print()

from faster_whisper import WhisperModel

print("加载模型...")
model = WhisperModel("small", device="cpu", compute_type="int8",
                     download_root=str(BASE / '_whisper_models'))

print("识别中（word timestamps）...")
t0 = time.time()

segments, info = model.transcribe(
    audio,
    language="zh",
    beam_size=5,
    word_timestamps=True,     # 关键：每个词的时间
    vad_filter=False,         # 关掉 VAD，保留原始时间
    condition_on_previous_text=False,
)

results = []
all_words = []

for seg in segments:
    words = []
    if seg.words:
        for wd in seg.words:
            words.append({
                'word': wd.word,
                'start': round(wd.start, 2),
                'end': round(wd.end, 2),
            })
            all_words.append(words[-1])

    results.append({
        'start': round(seg.start, 2),
        'end': round(seg.end, 2),
        'text': seg.text.strip(),
        'words': words,
    })

print("✅ 完成 %.0f 秒" % (time.time() - t0))
print()

print("=" * 76)
print("逐字时间轴")
print("=" * 76)
print()

for r in results:
    print("[%6.2fs - %6.2fs]  %s" % (r['start'], r['end'], r['text']))
    if r['words']:
        for wd in r['words']:
            print("    %6.2fs - %6.2fs  %s"
                  % (wd['start'], wd['end'], wd['word']))
    print()

# 保存
out = BASE / '_whisper_words.json'
out.write_text(json.dumps(results, ensure_ascii=False, indent=2),
               encoding='utf-8')
print("结果:", out)

try:
    WAV.unlink()
except Exception:
    pass
