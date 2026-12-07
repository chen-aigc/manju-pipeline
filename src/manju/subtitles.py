# -*- coding: utf-8 -*-
"""用 drawtext 绘制字幕（不依赖 libass，避免字体加载失败）。"""
import re
import subprocess
from pathlib import Path

from .tts import ffmpeg_path
from .video import best_encoder


def parse_srt(path):
    """解析 SRT → [(start, end, text), ...]"""
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\n\s*\n", raw.strip())
    out = []
    for blk in blocks:
        lines = [x for x in blk.splitlines() if x.strip()]
        if len(lines) < 3:
            continue
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", lines[1])
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
        text = " ".join(lines[2:])
        out.append((start, end, text))
    return out


def _esc(text):
    """drawtext 的转义：冒号、单引号、反斜杠、百分号"""
    t = text.replace("\\", "")
    t = t.replace(":", "\\:")
    t = t.replace("'", "\u2019")
    t = t.replace("%", "\\%")
    t = t.replace("\n", " ")
    return t



# 自动探测用的候选字体：先 Windows，再 macOS，最后 Linux 常见开源字体
_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyhbd.ttc",                    # Windows 微软雅黑 Bold
    r"C:\Windows\Fonts\msyh.ttc",                      # Windows 微软雅黑
    r"C:\Windows\Fonts\simhei.ttf",                    # Windows 黑体
    "/System/Library/Fonts/PingFang.ttc",                 # macOS 苹方
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",  # Linux Noto Sans CJK（OFL）
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",       # Linux 文泉驿正黑（GPL+FE）
)


def resolve_font_file(explicit=None):
    """决定字幕用哪个字体文件，返回可交给 ffmpeg drawtext 的转义路径（找不到返回 None）。

    优先级：显式传参 > config.SUBTITLE_FONT > 内置候选列表（按平台顺序探测）。

    为什么要抽成函数（原来是内联的 for 循环）：
        出片在 Windows/服务器两种环境跑，字体路径完全不同；
        抽出来才能单独写测试，也才能被其他字幕实现（如 libass）复用。
    """
    if explicit is None:
        from . import config
        explicit = getattr(config, "SUBTITLE_FONT", "")

    candidates = []
    if explicit:
        candidates.append(explicit)
    candidates.extend(_FONT_CANDIDATES)

    for fp in candidates:
        if not fp:
            continue
        if Path(fp).exists():
            # ffmpeg 的 filter 参数里路径要转义：Windows 反斜杠换正斜杠、盘符冒号要转义
            return fp.replace("\\", "/").replace(":", "\\:")
    return None


def burn_with_drawtext(video_path, srt_path, out_path,
                       fontsize=42, color="white", border=3):
    """逐条用 drawtext 画字幕。

    参数按 1080x1920 视频设计：
        fontsize 44   约等于屏幕宽度的 4%
        位置          底部往上 340 像素（画面下方约 1/4）
        bordercolor   黑色描边 3 像素
    """
    entries = parse_srt(srt_path)
    if not entries:
        return None

    font_file = resolve_font_file()

    filters = []
    for start, end, text in entries:
        if not text.strip():
            continue
        parts = [
            f"fontsize={fontsize}",
            f"fontcolor={color}",
            "bordercolor=black",
            f"borderw={border}",
            "x=(w-text_w)/2",
            "y=h-300",
            f"enable='between(t,{start:.3f},{end:.3f})'",
        ]
        if font_file:
            parts.insert(0, f"fontfile='{font_file}'")
        # 单行显示：超过 12 字就压缩字号，不换行
        one_line = text.replace("\n", " ").strip()
        if len(one_line) > 12:
            shrink = max(0.62, 12.0 / len(one_line))
            p2 = list(parts)
            for idx, x in enumerate(p2):
                if x.startswith("fontsize="):
                    p2[idx] = f"fontsize={int(fontsize * shrink)}"
            filters.append("drawtext=text='%s':%s" % (_esc(one_line), ":".join(p2)))
        else:
            filters.append("drawtext=text='%s':%s" % (_esc(one_line), ":".join(parts)))

    if not filters:
        return None

    vf = ",".join(filters)

    enc = "libx264" if best_encoder() == "h264_nvenc" else best_encoder()
    cmd = [
        ffmpeg_path(), "-y",
        "-i", str(Path(video_path).resolve()),
        "-filter_complex", "[0:v]" + vf + "[vout]",
        "-map", "[vout]", "-map", "0:a?",
        "-c:v", enc, "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "20",
        "-c:a", "copy",
        str(Path(out_path).resolve()),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=3600)
    if r.returncode != 0:
        print(f'[字幕] drawtext 失败：{(r.stderr or "")[-600:]}')
        return None
    return Path(out_path)


def _split(text, per_line=10):
    text = " ".join(str(text).split())
    if len(text) <= per_line:
        return [text]
    out, buf = [], ""
    for ch in text:
        buf += ch
        if ch in "。！？，；：、" and len(buf) >= per_line * 0.6:
            out.append(buf)
            buf = ""
        elif len(buf) >= per_line:
            out.append(buf)
            buf = ""
    if buf:
        out.append(buf)
    return out[:3]
