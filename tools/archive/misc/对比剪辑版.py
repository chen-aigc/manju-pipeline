# -*- coding: utf-8 -*-
"""对比你的剪辑版和原版的镜头时间，看时间轴是否还准。"""
import glob
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
PROJ = BASE / 'projects' / '断剑月白' / 'chapter_001'
USER_VIDEO = Path(r'C:\Users\ASUS\Desktop\11月20日.mp4')

FFMPEG = shutil.which('ffmpeg')
if not FFMPEG:
    FFMPEG = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffmpeg.exe', recursive=True)[0]

print("=" * 74)
print("对比：你的剪辑版 vs 原版")
print("=" * 74)
print()

print("原版: 21 段 × 4.06 秒 = 85.35 秒")
print("你的: 81.01 秒")
print("差:   %.2f 秒" % (85.35 - 81.01))
print()

# 从你的视频抽帧，和原版每 4 秒的位置对比
# 方法：每 4.06 秒抽一帧，看内容是否匹配原版对应镜头
out = BASE / '_字幕对比'
out.mkdir(exist_ok=True)

print("从你的视频每 4 秒抽一帧...")
for i in range(1, 21):
    t = (i - 1) * 4.05
    if t > 81:
        break
    fp = out / ('user_%02d.jpg' % i)
    r = subprocess.run(
        [FFMPEG, '-y', '-ss', str(t), '-i', str(USER_VIDEO),
         '-frames:v', '1', '-vf', 'scale=200:-1', '-q:v', '4', str(fp)],
        capture_output=True, timeout=120)

print("完成，看文件:")
for f in sorted(out.glob('user_*.jpg')):
    print("  %-16s %.0f KB" % (f.name, f.stat().st_size / 1024))

# 同时从原版抽帧对比
print()
print("从原版每 4.06 秒抽一帧...")
orig = PROJ / '断剑月白_第一章_雪夜.mp4'
for i in range(1, 22):
    t = (i - 1) * 4.06 + 0.5
    fp = out / ('orig_%02d.jpg' % i)
    r = subprocess.run(
        [FFMPEG, '-y', '-ss', str(t), '-i', str(orig),
         '-frames:v', '1', '-vf', 'scale=200:-1', '-q:v', '4', str(fp)],
        capture_output=True, timeout=120)

print("完成")
print()

# 拼对比图
from PIL import Image

print("生成对比图...")
imgs_u = sorted(out.glob('user_*.jpg'))
imgs_o = sorted(out.glob('orig_*.jpg'))

n = min(len(imgs_u), len(imgs_o))
W, H = 200, 356
canvas = Image.new('RGB', (W * 2, H * n), (240, 240, 240))

for i in range(n):
    iu = Image.open(imgs_u[i]).convert('RGB')
    io_ = Image.open(imgs_o[i]).convert('RGB')
    iu.thumbnail((W, H))
    io_.thumbnail((W, H))
    canvas.paste(iu, (0, i * H))
    canvas.paste(io_, (W, i * H))

cmp_path = BASE / '_11月20日预览' / 'compare.png'
canvas.save(cmp_path)
print("✅ 对比图:", cmp_path)
print("   左=你的版本  右=原版")
