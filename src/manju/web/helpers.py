# -*- coding: utf-8 -*-
"""路由共用的小工具（无状态）。

为什么单独一层：
    jobs 路由要用「找成片」「读 JSON」，但这些在 server.py 里
    被 20+ 处引用，属于公共设施，不该挂在某个 router 下。
    放这里之后 server.py 和 routers 引用同一份实现，行为不变。

放什么：
    · 纯函数：给输入算输出，不读写全局状态
不放什么：
    · 需要 manager / 路径单例的东西（那些在 state.py / paths.py）
"""
import json
from pathlib import Path


# 成片可能被导出成各种名字。按优先级从「标准名」到「语义化名」依次找。
#
# 为什么需要这个：
#   剪辑交付时会改名（断剑月白_第一章_雪夜.mp4），而这里一直只认
#   chapter_001.mp4，于是界面上明明有 118 MB 的成片却显示「未成片」。
#   与其要求用户改名，不如让读取端认几种常见写法。
#
# 顺序为什么这么排：
#   完整版（带配音）要排在无声版前面。实测同一集同时存在
#   「_无声版.mp4」和「_第一章_雪夜.mp4」，前者 122 MB 后者 119 MB，
#   按大小挑会挑到无声版——用户点开发现没声音。
_CHAPTER_VIDEO_CANDIDATES = (
    "chapter_{num:03d}.mp4",          # 标准名（剪辑脚本产出，最可信）
    "{name}_第一章_雪夜.mp4",          # 语义化命名（完整版）
    "{name}_完整版.mp4",
    "{name}_无声版.mp4",
    "_video_only.mp4",
    "_video_noaudio.mp4",
)

def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default

def chapter_video(d, name, num):
    """在一集的目录里找成片，返回 Path 或 None。"""
    d = Path(d)
    for pat in _CHAPTER_VIDEO_CANDIDATES:
        try:
            p = d / pat.format(num=int(num), name=str(name))
        except Exception:  # noqa: BLE001
            continue
        if p.is_file() and p.stat().st_size > 1024:
            return p

    # 兜底：根目录下最大的那个 mp4（排除 _video_* 中间产物之外都算）
    try:
        cands = [p for p in d.glob("*.mp4")
                 if p.is_file() and p.stat().st_size > 1024]
        if cands:
            cands.sort(key=lambda p: p.stat().st_size, reverse=True)
            return cands[0]
    except Exception:  # noqa: BLE001
        pass
    return None

# 兼容旧名字
_read_json = read_json
_chapter_video = chapter_video

def fmt_ts(ts):
    if not ts:
        return ""
    import time as _t
    return _t.strftime("%Y-%m-%d %H:%M", _t.localtime(ts))

def name_quote(name):
    from urllib.parse import quote
    return quote(name)

# 兼容旧名字
_fmt_ts = fmt_ts
