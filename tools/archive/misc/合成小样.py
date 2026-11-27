# -*- coding: utf-8 -*-
"""合成小样：7 秒画面 + 配音 + 字幕 + 去水印

画面：2 张图各 3.5 秒，缓慢推镜
音频：voice.mp3（6.82 秒）
字幕：烧进画面
水印：裁掉左上角 3%
"""
import sys
import os
import subprocess
import glob
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\deepseek文件区\manju\_小样素材'
FFMPEG = r'D:\deepseek文件区\manju\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
FONT = r'C:\Windows\Fonts\msyh.ttc'

# ===== 1. 处理图片：裁掉左上角水印 =====
def crop_watermark(src, dst, crop_ratio=0.035):
    im = Image.open(src).convert('RGB')
    w, h = im.size
    cw = int(w * crop_ratio)
    ch = int(h * crop_ratio)
    # 裁掉左、上各一点点，然后放大回原尺寸
    c = im.crop((cw, ch, w, h)).resize((w, h), Image.LANCZOS)
    c.save(dst, quality=96)
    return dst


# ===== 2. 生成带字幕的运镜视频 =====
def make_clip(img_path, out_path, dur, text_line, drawtext_y=1500):
    """Ken Burns + 字幕"""
    frames = int(dur * 24)
    z_expr = "min(zoom+0.0007,1.09)"

    # 字幕：半透明黑底 + 白字
    safe_text = text_line.replace("'", "\u2019").replace(":", "\\:")
    drawtext = (
        "drawtext=fontfile='%s':text='%s':"
        "fontcolor=white:fontsize=54:"
        "x=(w-text_w)/2:y=%d:"
        "box=1:boxcolor=black@0.35:boxborderw=20:"
        "enable='between(t,0.3,%f)'"
        % (FONT.replace('\\', '/').replace(':', '\\:'), safe_text, drawtext_y, dur)
    )

    vf = ("scale=2160:3840,"
          "zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
          "d=%d:s=1080x1920:fps=24,"
          "%s" % (z_expr, frames, drawtext))

    cmd = [FFMPEG, '-y', '-loop', '1', '-i', img_path, '-t', str(dur),
           '-vf', vf, '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
           '-r', '24', out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode == 0, (r.stderr or '')[-400:]


if __name__ == '__main__':
    print('=' * 70)
    print('合成小样')
    print('=' * 70)

    # 素材
    img1 = os.path.join(OUT, '01_林越门外.jpg')
    img2 = os.path.join(OUT, '02_月白灯下.jpg')
    voice = os.path.join(OUT, 'voice.mp3')

    # 1. 去水印
    c1 = os.path.join(OUT, 'c1.jpg')
    c2 = os.path.join(OUT, 'c2.jpg')
    crop_watermark(img1, c1)
    crop_watermark(img2, c2)
    print('水印已裁掉')

    # 2. 生成两段带字幕视频
    v1 = os.path.join(OUT, 'v1.mp4')
    v2 = os.path.join(OUT, 'v2.mp4')

    ok1, e1 = make_clip(c1, v1, 3.5, '第三年冬，雪下了一整夜')
    print('片段1（林越）:', 'OK' if ok1 else 'FAIL ' + e1[:150])

    ok2, e2 = make_clip(c2, v2, 3.5, '她说好等他回来，就一直等到了天亮')
    print('片段2（月白）:', 'OK' if ok2 else 'FAIL ' + e2[:150])

    if not (ok1 and ok2):
        sys.exit(1)

    # 3. 拼接 + 加音频
    lst = os.path.join(OUT, 'v_concat.txt')
    with open(lst, 'w', encoding='utf-8') as f:
        f.write("file '%s'\n" % v1.replace('\\', '/'))
        f.write("file '%s'\n" % v2.replace('\\', '/'))

    final = r'D:\deepseek文件区\manju\_小样_7秒_配音版.mp4'
    cmd = [FFMPEG, '-y',
           '-f', 'concat', '-safe', '0', '-i', lst,
           '-i', voice,
           '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
           '-shortest',
           final]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode == 0 and os.path.exists(final):
        sz = round(os.path.getsize(final) / 1024)
        print()
        print('✅ 成品: %s (%d KB)' % (final, sz))
    else:
        print('合成失败:', (r.stderr or '')[-500:])

    print()
    print('输出:', OUT)
