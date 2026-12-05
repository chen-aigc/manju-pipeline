# -*- coding: utf-8 -*-
"""生成 README 用的成品展示素材：一张四格拼图 + 一个 GIF。

为什么这两样：
    README 现在 0 张图。面试官/老板点开仓库，前 30 秒看不到任何画面，
    一个做漫剧的项目等于「只有文字说自己能出片」。
    四格拼图给「四种风格都能出」；GIF 给「视频真的会动」。

素材来源（都是实测产出，不是网图）：
    output/风格剧情测试/国漫_01_山巅.png      ← 同场景多镜
    output/风格剧情测试/写实_01_柜台.png
    output/风格剧情测试/写实_03_纸条.png
    output/风格剧情测试/国漫_02_拔剑.mp4      ← 转 GIF（4 秒）

输出：
    docs/images/showcase.png    四格拼图（宽 1600，约 1 MB）
    docs/images/baijian.gif     4 秒动图（宽 480，12fps，目标 < 4 MB）
"""
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"D:\deepseek文件区\manju")
SRC = ROOT / "output" / "风格剧情测试"
OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)

FFMPEG = r"C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe"

# 四格：两种风格 × 两个镜头
PANELS = [
    ("国漫 · 山巅", SRC / "国漫_01_山巅.png"),
    ("国漫 · 拔剑", SRC / "国漫_02_拔剑.png"),
    ("写实 · 柜台", SRC / "写实_01_柜台.png"),
    ("写实 · 纸条", SRC / "写实_03_纸条.png"),
]

TOTAL_W = 1600
GAP = 16
LABEL_H = 44
FONT = r"C:\Windows\Fonts\msyhbd.ttc"


def build_collage():
    imgs = []
    for label, p in PANELS:
        if not p.exists():
            print("  ⚠️ 缺图: %s" % p)
            continue
        imgs.append((label, Image.open(p).convert("RGB")))
    if len(imgs) < 4:
        print("  ❌ 素材不足，跳过拼图")
        return None

    cell_w = (TOTAL_W - GAP * 3) // 4
    # 统一按第一张的宽高比缩放
    ratios = [im.width / im.height for _, im in imgs]
    ratio = max(ratios)  # 取最宽的，保证不裁切
    cell_h = int(cell_w / ratio)

    H = cell_h + LABEL_H + GAP * 2
    canvas = Image.new("RGB", (TOTAL_W, H), (18, 22, 32))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(FONT, 22)
    except Exception:
        font = ImageFont.load_default()

    x = 0
    for i, (label, im) in enumerate(imgs):
        # 等比缩放到 cell
        w = cell_w
        h = int(w * im.height / im.width)
        thumb = im.resize((w, h), Image.LANCZOS)
        y_img = LABEL_H * 0 + GAP
        canvas.paste(thumb, (x, y_img))
        d.text((x + 8, y_img + h + 8), label, font=font, fill=(230, 236, 245))
        x += cell_w + GAP

    p = OUT / "showcase.png"
    canvas.save(p, optimize=True)
    print("  ✅ %s  %dx%d  %.0f KB" % (p.relative_to(ROOT), canvas.width, canvas.height,
                                      p.stat().st_size / 1024))
    return p


def build_gif():
    src = SRC / "国漫_02_拔剑.mp4"
    if not src.exists():
        print("  ⚠️ 缺视频: %s" % src)
        return None
    out = OUT / "baijian.gif"
    cmd = [
        FFMPEG, "-y",
        "-ss", "0.4", "-t", "3.6",          # 从 0.4s 起截 3.6 秒（避开首帧静止）
        "-i", str(src),
        "-vf", "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=3",
        "-loop", "0",
        str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.exists() and out.stat().st_size > 0:
        print("  ✅ %s  %.2f MB" % (out.relative_to(ROOT), out.stat().st_size / 1024 / 1024))
        return out
    print("  ❌ GIF 生成失败")
    print((r.stderr or "")[-600:])
    return None


def main():
    print("=== 四格拼图 ===")
    build_collage()
    print()
    print("=== 拔剑 GIF ===")
    build_gif()
    return 0


if __name__ == "__main__":
    sys.exit(main())
