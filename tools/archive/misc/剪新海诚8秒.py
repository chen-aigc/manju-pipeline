# -*- coding: utf-8 -*-
"""把新海诚风两段视频剪成 8 秒。

结构：
    镜01 屋檐  - 4 秒（完整保留，交代场景）
    镜02 偷看  - 4 秒（完整保留，情绪）

不加字幕、不加音乐，纯画面。
差别在于：加不加衔接处理。
"""
import glob
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
SRC = BASE / '风格测试'
OUT_DIR = BASE / '风格测试'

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

V1 = SRC / '新海诚_01_屋檐.mp4'
V2 = SRC / '新海诚_02_偷看.mp4'

if not V1.exists() or not V2.exists():
    print("❌ 视频不存在")
    sys.exit(1)


def build(name, filter_str, extra_args=None):
    """生成一个版本。"""
    out = OUT_DIR / name
    if out.exists():
        out.unlink()

    cmd = [
        FFMPEG, '-y',
        '-i', str(V1),
        '-i', str(V2),
        '-filter_complex', filter_str,
        '-map', '[vout]', '-map', '[aout]',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '19',
        '-c:a', 'aac', '-b:a', '192k',
    ]
    if extra_args:
        cmd.extend(extra_args)
    cmd.append(str(out))

    r = subprocess.run(cmd, capture_output=True, timeout=900)
    if r.returncode != 0:
        print("  ❌ %s" % name)
        print(r.stderr.decode('utf-8', 'replace')[-800:])
        return None
    return out


print("=" * 74)
print("新海诚风 8 秒版")
print("=" * 74)
print()

# ---- 版本 A：硬切（最直接）----
FILTER_A = (
    "[0:v]setpts=PTS-STARTPTS[v0];"
    "[1:v]setpts=PTS-STARTPTS[v1];"
    "[0:a]anull[a0];"
    "[1:a]anull[a1];"
    "[v0][a0][v1][a1]concat=n=2:v=1:a=1[vout][aout]"
)

print("版本 A：硬切")
out_a = build('05_新海诚_8秒_硬切.mp4', FILTER_A)
if out_a:
    print("  ✅ %.1f MB" % (out_a.stat().st_size / 1e6))
print()

# ---- 版本 B：淡入淡出（更柔和）----
# 0-3.5s 显示 V1，3.5-4.5s 交叉淡化，4.5-8s 显示 V2
FILTER_B = (
    # 都裁到 4 秒
    "[0:v]trim=0:4,setpts=PTS-STARTPTS,scale=720:1280[v0];"
    "[1:v]trim=0:4,setpts=PTS-STARTPTS,scale=720:1280[v1];"
    # 视频交叉淡化（0.6 秒）
    "[v0][v1]xfade=transition=fade:duration=0.6:offset=3.4[vx];"
    # 音频也淡化
    "[0:a]atrim=0:4,asetpts=PTS-STARTPTS,afade=t=out:st=3.4:d=0.6[a0];"
    "[1:a]atrim=0:4,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.6[a1];"
    "[a0][a1]amerge=inputs=2,pan=stereo|c0=c0|c1=c1[aout]"
)

print("版本 B：0.6 秒交叉淡化")
out_b = build('05_新海诚_8秒_淡化.mp4', FILTER_B)
if out_b:
    print("  ✅ %.1f MB" % (out_b.stat().st_size / 1e6))
print()

# ---- 版本 C：加首尾淡入淡出 + 硬切 ----
FILTER_C = (
    "[0:v]setpts=PTS-STARTPTS,fade=t=in:st=0:d=0.5[v0];"
    "[1:v]setpts=PTS-STARTPTS,fade=t=out:st=3.5:d=0.5[v1];"
    "[0:a]anull[a0];"
    "[1:a]anull[a1];"
    "[v0][a0][v1][a1]concat=n=2:v=1:a=1[vout][aout]"
)

print("版本 C：首尾淡入淡出 + 硬切")
out_c = build('05_新海诚_8秒_首尾淡.mp4', FILTER_C)
if out_c:
    print("  ✅ %.1f MB" % (out_c.stat().st_size / 1e6))
print()

print("=" * 74)
print("完成")
print("=" * 74)
for f in sorted(OUT_DIR.glob('05_新海诚*.mp4')):
    if FFPROBE:
        r = subprocess.run(
            [FFPROBE, '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=nw=1:nk=1', str(f)],
            capture_output=True, timeout=30)
        try:
            dur = float(r.stdout.decode().strip())
        except Exception:
            dur = 0
    else:
        dur = 0
    print("  %-32s %5.1f MB  %.2f 秒"
          % (f.name, f.stat().st_size / 1e6, dur))
