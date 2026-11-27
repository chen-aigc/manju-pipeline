# -*- coding: utf-8 -*-
"""从用户剪的 81 秒版剪出 15 秒精华版。

片段时间点是从实际抽帧分析出来的。
"""
import glob
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
SRC = BASE / '字幕输出' / '断剑月白_字幕版.mp4'
OUT_DIR = BASE / '成片交付'
OUT = OUT_DIR / '04_测试版_15秒.mp4'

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

if not SRC.exists():
    print("❌ 源视频不存在:", SRC)
    sys.exit(1)

# 15 秒结构：4+4+3+4
SEGMENTS = [
    (8.0, 4.0, '林越特写（带血）—— 开场抓人'),
    (16.0, 4.0, '月白伸手 —— 「进来」'),
    (32.0, 3.0, '月白抬眼 —— 情绪'),
    (48.0, 4.0, '林越微笑 —— 转折收尾'),
]

total = sum(d for _, d, _ in SEGMENTS)
print("=" * 70)
print("剪 15 秒测试版")
print("=" * 70)
print()
print("源: %s（81 秒 4K）" % SRC.name)
print()
print("结构（共 %.0f 秒）:" % total)
for start, dur, desc in SEGMENTS:
    print("  %5.1fs 起  取 %.0f 秒   %s" % (start, dur, desc))
print()

OUT_DIR.mkdir(exist_ok=True)

# 用 filter_complex 精确裁切拼接
parts = []
for i, (start, dur, _) in enumerate(SEGMENTS):
    parts.append(
        "[0:v]trim=start=%.3f:duration=%.3f,setpts=PTS-STARTPTS[v%d]"
        % (start, dur, i))
    parts.append(
        "[0:a]atrim=start=%.3f:duration=%.3f,asetpts=PTS-STARTPTS[a%d]"
        % (start, dur, i))

filter_str = ';'.join(parts)

# 拼接
concat_in = ''.join('[v%d][a%d]' % (i, i) for i in range(len(SEGMENTS)))
filter_str += (';' + concat_in +
               'concat=n=%d:v=1:a=1[vout][aout]'
               % len(SEGMENTS))

cmd = [
    FFMPEG, '-y',
    '-i', str(SRC),
    '-filter_complex', filter_str,
    '-map', '[vout]',
    '-map', '[aout]',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
    '-c:a', 'aac', '-b:a', '192k',
    str(OUT),
]

print("编码中（4K，约 1-2 分钟）...")
r = subprocess.run(cmd, capture_output=True, timeout=1800)

if r.returncode != 0:
    err = r.stderr.decode('utf-8', 'replace')
    print("❌ 失败:")
    print(err[-2000:])
    sys.exit(1)

print("✅ 完成: %.1f MB" % (OUT.stat().st_size / 1e6))
print()

# 验证
if FFPROBE:
    r2 = subprocess.run(
        [FFPROBE, '-v', 'error',
         '-show_entries',
         'format=duration,size:stream=width,height,r_frame_rate,codec_name',
         '-of', 'json', str(OUT)],
        capture_output=True, timeout=30)
    print(r2.stdout.decode('utf-8', 'replace'))

print("输出:", OUT)
