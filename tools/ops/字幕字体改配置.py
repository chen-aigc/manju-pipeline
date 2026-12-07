# -*- coding: utf-8 -*-
"""漫剧：字幕字体改成可配置（默认仍用系统字体，可指向开源字体）。

改动：
    config.py     新增 SUBTITLE_FONT（默认空 = 自动探测系统字体）
    subtitles.py  字体解析抽成函数 resolve_font_file()，优先用配置

为什么值得改（三个理由）：
    1. 原实现把 C:\\Windows\\Fonts\\msyhbd.ttc 写死在代码里 —— 换到 Linux 服务器出片会找不到字体，
       迁移指南里只能写「自己改代码」。
    2. 微软雅黑是 Windows 授权字体。渲染进视频一般没问题，但如果要商业交付/开源分发，
       换成开源字体（思源黑体 / Noto Sans SC，SIL OFL 1.1）更干净。
    3. 客户/自己可以用任意字体（比如喜欢的思源宋体），不用改代码。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju\src\manju")
CFG = R / "config.py"
SUB = R / "subtitles.py"

CFG_ANCHOR = '# ---------------- 导出 ----------------\nEDIT_EXPORT_PACK = env("EDIT_EXPORT_PACK", "1") == "1"\n'
CFG_NEW = CFG_ANCHOR + '''
# ---------------- 字幕字体 ----------------
# 留空 = 自动探测系统字体（Windows 用微软雅黑，macOS/Linux 依次试苹方/思源等）
# 想用特定字体（比如开源的思源黑体）就填绝对路径，例如：
#   SUBTITLE_FONT=D:/fonts/SourceHanSansSC-Bold.otf
# 为什么做成配置：原来硬编码 C:\\Windows\\Fonts\\msyhbd.ttc，
# 换 Linux 出片就得改代码；而且微软雅黑是 Windows 授权字体，
# 商业交付时换开源字体（SIL OFL）更干净。
SUBTITLE_FONT = env("SUBTITLE_FONT", "")
'''

OLD_SUB = '''    # 字体文件优先指定，避免 ffmpeg 找不到系统字体
    font_file = None
    for fp in (r"C:\\Windows\\Fonts\\msyhbd.ttc",
               r"C:\\Windows\\Fonts\\msyh.ttc",
               r"C:\\Windows\\Fonts\\simhei.ttf"):
        if Path(fp).exists():
            font_file = fp.replace("\\\\", "/").replace(":", "\\\\:")
            break
'''

NEW_SUB = '''    font_file = resolve_font_file()
'''

HELPER = '''
# 自动探测用的候选字体：先 Windows，再 macOS，最后 Linux 常见开源字体
_FONT_CANDIDATES = (
    r"C:\\Windows\\Fonts\\msyhbd.ttc",                    # Windows 微软雅黑 Bold
    r"C:\\Windows\\Fonts\\msyh.ttc",                      # Windows 微软雅黑
    r"C:\\Windows\\Fonts\\simhei.ttf",                    # Windows 黑体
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
            return fp.replace("\\\\", "/").replace(":", "\\\\:")
    return None

'''

OLD_HEAD = '''def burn_with_drawtext(video_path, srt_path, out_path,'''
NEW_HEAD = HELPER + '''
def burn_with_drawtext(video_path, srt_path, out_path,'''


def main():
    # ---- config.py ----
    c = CFG.read_text(encoding="utf-8")
    if "SUBTITLE_FONT" in c:
        print("  - config.py 已有 SUBTITLE_FONT")
    else:
        if CFG_ANCHOR not in c:
            raise SystemExit("config.py 锚点不匹配")
        c = c.replace(CFG_ANCHOR, CFG_NEW, 1)
        CFG.write_text(c, encoding="utf-8")
        print("  ✅ config.py：新增 SUBTITLE_FONT")

    # ---- subtitles.py ----
    s = SUB.read_text(encoding="utf-8")
    if "resolve_font_file" in s:
        print("  - subtitles.py 已改过")
        return 0
    if OLD_SUB not in s:
        print("  ⚠️ subtitles.py 字体块锚点不匹配，打印实际内容：")
        for i, l in enumerate(s.split("\n"), 1):
            if "Fonts" in l or "font_file" in l:
                print("     %4d %s" % (i, l.strip()[:90]))
        return 1
    s = s.replace(OLD_SUB, NEW_SUB, 1)
    if OLD_HEAD not in s:
        raise SystemExit("subtitles.py 函数锚点不匹配")
    s = s.replace(OLD_HEAD, NEW_HEAD, 1)
    SUB.write_text(s, encoding="utf-8")
    print("  ✅ subtitles.py：resolve_font_file() + 配置优先")
    return 0


if __name__ == "__main__":
    sys.exit(main())
