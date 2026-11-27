# -*- coding: utf-8 -*-
"""状态体检：核对 state.json 的记录和磁盘上的实际文件是否一致。

为什么需要
----------
2026-11-27 踩到一个真实事故：
    断剑月白第 1 集的 state.json 是 11-20 的旧版（41 项），
    而 11-26 那集真实跑完时写的是 114 项。
    结果：22 个配音项在记录里查不到，审核页显示 11-20 的进度。
    数据文件本身没丢（audio/ 里 68 个文件都在），只有进度记录落后。

这事的危害不在「看不见进度」，而在**下次重跑会重复花钱**：
    管线按 state 判断「这项做过没有」，记录里没有就当没做 → 重新生成一遍。
    出图一项 ¥0.20，40 镜重跑就是 ¥8；视频一项 ¥4，重跑一次 ¥160。

自动备份解决不了这个：备份只是能回滚，不能告诉你「现在这份是旧的」。
所以需要一次体检，主动比对三方：
    1. state.json 怎么说
    2. 磁盘上有什么
    3. 两者的时间戳差多少

检查项
------
    E1  state 说 ok 但文件不存在        —— 记录骗人，最严重
    E2  state 说 ok 但 path 为 null    —— 记录不完整
    W1  磁盘有主命名文件但 state 没记录  —— 记录落后，会重复花钱
    W2  state 的 updated_at 明显早于磁盘最新文件 —— 进度落后
    I1  视频降级数量                   —— 只是提示，不算错

什么叫「主命名」
--------------
各类产物有固定命名（管线的约定）：
    images/shot_XX.png      分镜图
    videos_v2/shot_XX.mp4   视频片段
    audio/sXX_YY.mp3        某镜第几句配音
除此之外的（fix_03.png、seed_03.png 这类人工修的/对比用的）不算主产物，
不参与「磁盘有但没记录」的判定，否则天天误报。
"""
import datetime as _dt
import json
import re
from pathlib import Path

# 主产物命名规则：目录 -> (正则, 说明)
MAIN_PATTERNS = {
    "images": (re.compile(r"^shot_(\d+)\.(png|jpg|jpeg|webp)$", re.I), "分镜图"),
    "videos_v2": (re.compile(r"^shot_(\d+)\.mp4$", re.I), "视频片段"),
    "videos": (re.compile(r"^shot_(\d+)\.mp4$", re.I), "视频片段"),
    "audio": (re.compile(r"^s(\d+)_(\d+)\.mp3$", re.I), "配音"),
}

# updated_at 比磁盘最新文件早这么多天，就认为进度落后
STALE_DAYS = 1.0


def _parse_ts(s):
    """解析 ISO 时间串。失败返回 None（不要因为一条脏数据把体检搞崩）。"""
    if not s:
        return None
    try:
        return _dt.datetime.fromisoformat(str(s)[:19])
    except (ValueError, TypeError):
        return None


def _load_state(chapter_dir):
    p = Path(chapter_dir) / "state.json"
    if not p.exists():
        return None, "state.json 不存在"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return None, "state.json 读不了：%s" % str(exc)[:80]
    if not isinstance(data, dict):
        return None, "state.json 结构不对（顶层不是对象）"
    return data, ""


def _newest_disk_mtime(chapter_dir):
    """磁盘上主产物里最新的一个修改时间，用来和 state.updated_at 比。"""
    newest = 0.0
    newest_file = ""
    for sub in MAIN_PATTERNS:
        d = Path(chapter_dir) / sub
        if not d.is_dir():
            continue
        for f in d.iterdir():
            if not f.is_file():
                continue
            try:
                m = f.stat().st_mtime
            except OSError:
                continue
            if m > newest:
                newest = m
                newest_file = "%s/%s" % (sub, f.name)
    return newest, newest_file


def check_chapter(chapter_dir):
    """对一集做状态体检。

    Returns:
        {
          "ok": bool,                 整体是否没发现问题
          "chapter_dir": str,
          "summary": {...},           数字概览
          "issues": [ {level, code, msg, detail}, ... ]
        }
    """
    chapter_dir = Path(chapter_dir)
    issues = []

    def add(level, code, msg, detail=""):
        issues.append({"level": level, "code": code, "msg": msg,
                       "detail": detail})

    state, err = _load_state(chapter_dir)
    if state is None:
        return {
            "ok": False,
            "chapter_dir": str(chapter_dir),
            "summary": {},
            "issues": [{"level": "ERROR", "code": "NO_STATE",
                        "msg": err, "detail": ""}],
        }

    items = state.get("items") or {}
    if not isinstance(items, dict):
        items = {}

    # 成片的实际文件名可能是语义化名字（断剑月白_第一章_雪夜.mp4），
    # 而 state 里记的是标准的 chapter_001.mp4。
    # 导出/改名之后这条会误报「文件不存在」，所以先看看目录里有没有别的 mp4。
    # （assets_mgr.py 的 find_video / server.py 的 _find_video 也是同样思路）
    #
    # 下划线开头的（_video_noaudio.mp4 / _video_only.mp4）是剪辑中间产物，
    # 不能当成成片，否则提示里会显示错的文件名。
    all_mp4 = [f for f in chapter_dir.glob("*.mp4") if f.is_file()]
    loose_videos = [f for f in all_mp4 if not f.name.startswith("_")]
    if not loose_videos:
        loose_videos = all_mp4

    # ---------------- 逐项核对 path ----------------
    referenced = set()       # 已被 state 引用的绝对路径
    by_status = {}
    for key, v in items.items():
        if not isinstance(v, dict):
            continue
        st = str(v.get("status") or "unknown")
        by_status[st] = by_status.get(st, 0) + 1

        raw = v.get("path")
        if raw:
            referenced.add(str(Path(raw)))
            exists = Path(raw).exists()
            if not exists and key == "edit" and loose_videos:
                # 成片只是被改了个名字，不算丢
                exists = True
                add("INFO", "VIDEO_RENAMED",
                    "成片文件名是「%s」（state 里记的是 %s）"
                    % (loose_videos[0].name, Path(raw).name), "")
            if not exists and st in ("ok", "degraded"):
                # E1：记录说做完了，文件却不在
                add("ERROR", "MISSING_FILE",
                    "第 %s 项记录为 %s，但文件不存在" % (key, st),
                    str(raw))
        else:
            if st == "ok":
                # E2：ok 却没有产物路径 —— 这条记录不可信
                add("WARN", "NO_PATH",
                    "第 %s 项状态 ok，但没有记录产物路径" % key, "")

    # ---------------- 磁盘主产物 vs state 记录 ----------------
    for sub, (pat, label) in MAIN_PATTERNS.items():
        d = chapter_dir / sub
        if not d.is_dir():
            continue
        unrecorded = []
        for f in sorted(d.iterdir()):
            if not f.is_file() or not pat.match(f.name):
                continue
            if str(f) in referenced:
                continue
            unrecorded.append(f.name)
        if unrecorded:
            add("WARN", "UNRECORDED",
                "%s：磁盘上有 %d 个文件没记进 state（重跑会重复生成、重复花钱）"
                % (label, len(unrecorded)),
                ", ".join(unrecorded[:8])
                + (" …" if len(unrecorded) > 8 else ""))

    # ---------------- 时间戳比对 ----------------
    state_ts = _parse_ts(state.get("updated_at"))
    newest, newest_file = _newest_disk_mtime(chapter_dir)
    lag_days = None
    if state_ts and newest:
        disk_ts = _dt.datetime.fromtimestamp(newest)
        lag_days = (disk_ts - state_ts).total_seconds() / 86400.0
        if lag_days > STALE_DAYS:
            add("WARN", "STALE_STATE",
                "state 记录比磁盘文件旧 %.1f 天（state=%s，最新文件=%s）"
                % (lag_days, state_ts.strftime("%m-%d %H:%M"),
                   disk_ts.strftime("%m-%d %H:%M")),
                newest_file)

    # ---------------- 提示类 ----------------
    degraded = by_status.get("degraded", 0)
    if degraded:
        add("INFO", "DEGRADED",
            "%d 项是降级状态（通常是视频没生成，用静态图代替）" % degraded, "")

    fatal = [x for x in issues if x["level"] == "ERROR"]
    return {
        "ok": not fatal,
        "chapter_dir": str(chapter_dir),
        "summary": {
            "items": len(items),
            "by_status": by_status,
            "disk_newest": (
                _dt.datetime.fromtimestamp(newest).isoformat(timespec="seconds")
                if newest else ""),
            "state_updated_at": state.get("updated_at") or "",
            "lag_days": round(lag_days, 2) if lag_days is not None else None,
            "errors": len(fatal),
            "warns": len([x for x in issues if x["level"] == "WARN"]),
            "infos": len([x for x in issues if x["level"] == "INFO"]),
        },
        "issues": issues,
    }


def check_project(project_dir):
    """对一个项目下所有集做体检。"""
    project_dir = Path(project_dir)
    out = []
    for d in sorted(project_dir.glob("chapter_*")):
        if d.is_dir():
            r = check_chapter(d)
            r["chapter"] = d.name.replace("chapter_", "")
            out.append(r)
    return out
