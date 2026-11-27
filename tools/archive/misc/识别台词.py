# -*- coding: utf-8 -*-
"""用 faster-whisper 识别视频里的台词，生成精确时间轴。

模型：small（平衡速度和准确度）
语言：中文
"""
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

VIDEO = Path(r'C:\Users\ASUS\Desktop\11月20日.mp4')

if not VIDEO.exists():
    print("❌ 视频不存在")
    sys.exit(1)

print("=" * 74)
print("语音识别")
print("=" * 74)
print()
print("视频:", VIDEO.name)
print("模型: small（约 460 MB，首次会下载）")
print()

from faster_whisper import WhisperModel

t0 = time.time()
print("加载模型...")
model = WhisperModel(
    "small",
    device="cpu",
    compute_type="int8",
    download_root=str(Path(r'D:\deepseek文件区\manju\_whisper_models')),
)
print("✅ 模型加载完成 %.0f 秒" % (time.time() - t0))
print()

t0 = time.time()
print("识别中...")
segments, info = model.transcribe(
    str(VIDEO),
    language="zh",
    beam_size=5,
    vad_filter=True,               # 语音活动检测，过滤静音
    vad_parameters=dict(min_silence_duration_ms=500),
)

print("检测语言: %s (概率 %.2f)" % (info.language, info.language_probability))
print()

results = []
for seg in segments:
    results.append({
        'start': round(seg.start, 2),
        'end': round(seg.end, 2),
        'text': seg.text.strip(),
    })

elapsed = time.time() - t0

print("=" * 74)
print("识别结果（%d 段，耗时 %.0f 秒）" % (len(results), elapsed))
print("=" * 74)
print()
print("  %-8s %-8s %s" % ('开始', '结束', '文本'))
print("  " + "-" * 68)

for r in results:
    print("  %6.2fs  %6.2fs  %s" % (r['start'], r['end'], r['text']))

print()

# 保存
import json

out = Path(r'D:\deepseek文件区\manju\_whisper_raw.json')
out.write_text(json.dumps(results, ensure_ascii=False, indent=2),
               encoding='utf-8')
print("原始结果:", out)
