# -*- coding: utf-8 -*-
"""根据识别结果生成 SRT 字幕 + 硬字幕视频。

关键：用识别出的准确时间，配上正确的原文（whisper 识别有错字）。
"""
import glob
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
VIDEO = Path(r'C:\Users\ASUS\Desktop\11月20日.mp4')
OUT_DIR = BASE / '字幕输出'
OUT_DIR.mkdir(exist_ok=True)

# 根据识别结果 + 原剧本，手写正确的时间轴
# 格式：(开始, 结束, 文本)
SUBTITLES = [
    (0.00, 4.20, '那年雪夜，他站在院门外'),
    (6.00, 11.50, '他怕血弄脏她刚扫净的台阶'),
    (11.90, 13.20, '进来。'),
    (17.30, 19.30, '她把他按在灯下'),
    (24.70, 26.30, '疼就说。'),
    (26.60, 27.80, '不疼。'),
    (35.60, 37.10, '骗人。'),
    (39.50, 41.30, '你手都在抖。'),
    (47.40, 49.60, '窗外雪落无声'),
    (52.00, 53.60, '疼就说。'),
    (53.70, 54.90, '不疼。'),
    (55.60, 57.10, '骗人。'),
    (57.50, 59.30, '你手都在抖。'),
    (70.00, 73.20, '林越低下头，喉结动了动'),
]


def to_srt_time(sec):
    """秒 → SRT 时间格式。"""
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int((sec - int(sec)) * 1000)
    return '%02d:%02d:%02d,%03d' % (h, m, s, ms)


# 生成 SRT
srt_lines = []
for i, (start, end, text) in enumerate(SUBTITLES, 1):
    srt_lines.append(str(i))
    srt_lines.append('%s --> %s'
                     % (to_srt_time(start), to_srt_time(end)))
    srt_lines.append(text)
    srt_lines.append('')

srt_path = OUT_DIR / '断剑月白.srt'
srt_path.write_text('\n'.join(srt_lines), encoding='utf-8-sig')

print("=" * 74)
print("SRT 字幕")
print("=" * 74)
print()
print(srt_path)
print()
print('\n'.join(srt_lines[:30]))
print("...")
print()

# ================================================================
# 生成 ASS 字幕（更好控制样式）
# ================================================================
def to_ass_time(sec):
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int((sec - int(sec)) * 100)
    return '%d:%02d:%02d.%02d' % (h, m, s, cs)


# 视频是 2160x3840，字幕字号按比例
ASS_HEADER = '''[Script Info]
ScriptType: v4.00+
PlayResX: 2160
PlayResY: 3840
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,110,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,6,3,2,60,60,240,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''

ass_lines = [ASS_HEADER]
for start, end, text in SUBTITLES:
    ass_lines.append('Dialogue: 0,%s,%s,Default,,0,0,0,,%s'
                     % (to_ass_time(start), to_ass_time(end), text))

ass_path = OUT_DIR / '断剑月白.ass'
ass_path.write_text(''.join(ass_lines), encoding='utf-8')

print("ASS 字幕:", ass_path)
print()

# ================================================================
# 生成硬字幕视频
# ================================================================
print("=" * 74)
print("烧制硬字幕")
print("=" * 74)
print()

FFMPEG = shutil.which('ffmpeg')
if not FFMPEG:
    FFMPEG = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)[0]

out_video = OUT_DIR / '断剑月白_字幕版.mp4'

# ass 文件路径需要转义（Windows 盘符冒号）
ass_filter_path = str(ass_path).replace('\\', '/').replace(':', '\\:')

cmd = [
    FFMPEG, '-y',
    '-i', str(VIDEO),
    '-vf', "ass='%s'" % ass_filter_path,
    '-c:v', 'libx264',
    '-preset', 'medium',
    '-crf', '20',
    '-c:a', 'copy',
    str(out_video),
]

print("烧字幕中（4K 视频，可能较慢）...")
r = subprocess.run(cmd, capture_output=True, timeout=3600)

if r.returncode != 0:
    err = r.stderr.decode('utf-8', 'replace')
    print("❌ 失败:")
    print(err[-2000:])
    sys.exit(1)

print("✅ 完成: %.1f MB" % (out_video.stat().st_size / 1e6))
print(out_video)
