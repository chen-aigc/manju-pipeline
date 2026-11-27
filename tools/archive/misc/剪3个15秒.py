# -*- coding: utf-8 -*-
"""用精确时间点重剪 15 秒版。

时间点来自 81 帧逐秒分析。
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

FFMPEG = shutil.which('ffmpeg')
FFPROBE = None
if not FFMPEG:
    cands = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)
    if cands:
        FFPEG = cands[0]
        FFMPEG = cands[0]
if FFMPEG:
    p = Path(FFMPEG).parent / 'ffprobe.exe'
    if p.exists():
        FFPROBE = str(p)

# 三个方案，各 15 秒
PLANS = {
    'A_剧情版': [
        (5.0, 3.5, '林越侧脸特写（带血，最抓眼）'),
        (12.0, 3.0, '月白伸手——"进来"'),
        (31.0, 4.0, '月白抬眼（最好看的一张）'),
        (49.0, 4.0, '林越微笑（转折收尾）'),
    ],
    'B_情绪版': [
        (31.0, 4.0, '月白抬眼（开场即情绪）'),
        (36.0, 4.0, '林越别过脸（冲突）'),
        (49.0, 3.5, '林越微笑（和解）'),
        (70.0, 4.0, '月白闭眼雪落睫毛（收尾）'),
    ],
    'C_雪夜版': [
        (0.0, 3.5, '雪夜院门外（交代场景）'),
        (12.0, 3.5, '月白伸手——"进来"'),
        (49.0, 3.5, '林越微笑'),
        (70.0, 4.0, '月白闭眼雪落（收尾）'),
    ],
}


def build(name, segments):
    """生成一个版本。"""
    out = OUT_DIR / ('04_测试版_15秒_%s.mp4' % name)
    if out.exists():
        out.unlink()

    parts = []
    for i, (start, dur, _) in enumerate(segments):
        parts.append(
            "[0:v]trim=start=%.3f:duration=%.3f,setpts=PTS-STARTPTS[v%d]"
            % (start, dur, i))
        parts.append(
            "[0:a]atrim=start=%.3f:duration=%.3f,asetpts=PTS-STARTPTS[a%d]"
            % (start, dur, i))

    fs = ';'.join(parts)
    concat_in = ''.join('[v%d][a%d]' % (i, i) for i in range(len(segments)))
    fs += (';' + concat_in +
           'concat=n=%d:v=1:a=1[vout][aout]' % len(segments))

    cmd = [
        FFMPEG, '-y', '-i', str(SRC),
        '-filter_complex', fs,
        '-map', '[vout]', '-map', '[aout]',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
        '-c:a', 'aac', '-b:a', '192k',
        str(out),
    ]

    r = subprocess.run(cmd, capture_output=True, timeout=1800)
    if r.returncode != 0:
        print("  ❌ %s 失败" % name)
        print(r.stderr.decode('utf-8', 'replace')[-800:])
        return None

    return out


print("=" * 70)
print("剪 3 个 15 秒版本")
print("=" * 70)
print()

for name, segs in PLANS.items():
    total = sum(d for _, d, _ in segs)
    print("%s（%.0f 秒）:" % (name, total))
    for start, dur, desc in segs:
        print("  %5.1fs → %.1fs   %s" % (start, dur, desc))
    print()

    out = build(name, segs)
    if out:
        print("  ✅ %.1f MB  %s" % (out.stat().st_size / 1e6, out.name))
    print()

print("=" * 70)
print("完成")
print("=" * 70)
for f in sorted(OUT_DIR.glob('04_测试版*.mp4')):
    print("  %-40s %6.1f MB" % (f.name, f.stat().st_size / 1e6))
