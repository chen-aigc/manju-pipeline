# -*- coding: utf-8 -*-
"""准备 6 秒小样素材：2 张图 + 运镜视频"""
import sys
import os
import glob
import shutil
import subprocess

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image, ImageDraw, ImageFont

DESK = os.path.join(os.environ['USERPROFILE'], 'Desktop')
OUT = r'D:\deepseek文件区\manju\_小样素材'
os.makedirs(OUT, exist_ok=True)

FFMPEG = r'D:\deepseek文件区\manju\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'

# 挑选素材
files = glob.glob(os.path.join(DESK, 'jimeng-2026-11-17-*.png'))

picks = []
# 林越：8034-1
f_ly = [f for f in files if '8034-1' in f]
if f_ly:
    picks.append(('01_林越门外', f_ly[0]))

# 月白：3474
f_yb = [f for f in files if '3474' in f]
if f_yb:
    picks.append(('02_月白灯下', f_yb[0]))

print('选中素材:')
for name, f in picks:
    im = Image.open(f)
    print('  %s <- %s (%dx%d)' % (name, os.path.basename(f)[:40], im.width, im.height))

# 复制为 png + jpg
for name, src in picks:
    dst_png = os.path.join(OUT, name + '.png')
    shutil.copy2(src, dst_png)
    im = Image.open(src).convert('RGB')
    im.save(os.path.join(OUT, name + '.jpg'), quality=96)
    print('  已存:', name)

# 生成运镜视频（每张 3 秒，缓慢推近）
def make_kenburns(img_path, out_path, dur=3.0, fps=24, W=1080, H=1920):
    """Ken Burns 推镜：从 1.0 放大到 1.10"""
    zoom = 1.10
    # zoompan 滤镜：每帧递增
    frames = int(dur * fps)
    z_expr = "min(zoom+0.0008,1.10)"
    vf = ("scale=%d:%d,"
          "zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
          "d=%d:s=%dx%d:fps=%d" % (W*2, H*2, z_expr, frames, W, H, fps))
    cmd = [FFMPEG, '-y', '-loop', '1', '-i', img_path, '-t', str(dur),
           '-vf', vf, '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
           '-r', str(fps), out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode == 0, (r.stderr or '')[-300:]


print()
print('生成运镜视频...')
vids = []
for name, src in picks:
    img = os.path.join(OUT, name + '.jpg')
    vid = os.path.join(OUT, name + '.mp4')
    ok, err = make_kenburns(img, vid)
    if ok and os.path.exists(vid):
        sz = round(os.path.getsize(vid) / 1024)
        print('  %s -> %d KB' % (name, sz))
        vids.append(vid)
    else:
        print('  %s 失败: %s' % (name, err[:200]))

# 拼接
if len(vids) >= 2:
    concat_list = os.path.join(OUT, 'concat.txt')
    with open(concat_list, 'w', encoding='utf-8') as f:
        for v in vids:
            f.write("file '%s'\n" % v.replace('\\', '/'))
    final = r'D:\deepseek文件区\manju\_小样_6秒.mp4'
    cmd = [FFMPEG, '-y', '-f', 'concat', '-safe', '0', '-i', concat_list,
           '-c', 'copy', final]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode == 0 and os.path.exists(final):
        print()
        print('✅ 成品: %s  (%d KB)' % (final, round(os.path.getsize(final) / 1024)))
    else:
        print('拼接失败:', (r.stderr or '')[-300:])

print()
print('输出目录:', OUT)
