# -*- coding: utf-8 -*-
"""人工待办闭环：导出 → 人工补 → 导回。

为什么需要它
------------
管线跑完会写两处「需要人管」的东西：

    manual_todo/todos.json   管线自动记的（视频没生成、图被标废、文件损坏…）
    manual_todo/bad_shots.json  人工审核标的（review.BadShots）

之前这两份只有 Web 界面能看，命令行和剪辑同学拿不到。
真实场景是：跑完 → 想让人挑一遍 → 人工补几张图/几个视频 → 只重跑被处理过的镜。

设计取舍（和 review.py 一样，不去改 todos.json 的原因）
--------------------------------------------------------
1. **导出文件是给人填的**：xlsx 一列一列摆好，附「怎么填」说明页。
2. **导回只认「动作」列**：重跑 / 人工补 / 跳过 / 空（不动）。
   不猜、不模糊匹配 —— 表格里多写文字不会出意外。
3. **写回仍然走各自的原存储**：
   · 重跑 → review.BadShots.mark()（后续只重跑这些镜）
   · 人工补 → 检查 manual/ 下有没有对应文件，没有就提示
   · 跳过 → BadShots.unmark()（不再算问题）
4. **不改 todos.json**：那是管线自动写的，人工动它会在下次重跑时被覆盖。

表格列
------
    镜号 | 类型 | 原因 | 建议 | 动作 | 备注 | 现有文件
用户只需要填「动作」（和可选的备注）。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

SHEET_NAME = "待人工处理"
EXPORT_NAME = "待人工清单.xlsx"
JSON_NAME = "待人工清单.json"

ACTIONS = ("重跑", "人工补", "跳过")
ACTION_HELP = {
    "重跑": "把这一镜标记为废，下次只重跑这些镜（省掉整集重跑的钱）",
    "人工补": "我从别处拿到图/视频放到 manual/ 对应目录了，管线下次会优先用它",
    "跳过": "这镜我确认没问题，取消标记",
}

COLUMNS = ["镜号", "类型", "原因", "建议", "动作", "备注", "现有文件"]


# ================================================================ 收集
def _chapter_dir(projects_dir, name, chapter):
    return Path(projects_dir) / name / ("chapter_%03d" % chapter)


def _load_todos(chapter_dir: Path):
    p = chapter_dir / "manual_todo" / "todos.json"
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    return data if isinstance(data, list) else data.get("items", [])


def _find_media(chapter_dir: Path, kind: str, shot):
    """给每条待办找一下「现在已经有什么文件」，方便人工判断。"""
    if shot in (None, "", 0):
        return ""
    stem = "shot_%03d" % int(shot) if str(shot).isdigit() else str(shot)
    sub = {"image": "images", "video": "videos", "audio": "audio"}.get(kind, "images")
    for ext in (".png", ".jpg", ".mp4", ".mp3", ".wav"):
        p = chapter_dir / sub / (stem + ext)
        if p.exists():
            return str(p.relative_to(chapter_dir))
    return ""


def collect(projects_dir, name, chapter):
    """把 todos + 人工标废合并成一张待办表。"""
    from manju.core.review import BadShots

    chapter_dir = _chapter_dir(projects_dir, name, chapter)
    rows = []

    bad = BadShots(chapter_dir)

    # ① 管线自动记的待办
    for item in _load_todos(chapter_dir):
        kind = item.get("kind") or item.get("stage") or ""
        shot = item.get("shot")
        rows.append({
            "镜号": shot if shot not in (None, "") else "",
            "类型": kind,
            "原因": (item.get("reason") or "")[:300],
            "建议": "重跑",
            "动作": "",
            "备注": "",
            "现有文件": _find_media(chapter_dir, kind, shot),
            "_source": "todos",
        })

    # ② 人工标废（review.BadShots）
    for b in bad.all():
        shot = b.get("shot")
        reason = b.get("reason") or "人工标记"
        rows.append({
            "镜号": shot if shot is not None else "",
            "类型": "review",
            "原因": reason,
            "建议": "重跑",
            "动作": "",
            "备注": "",
            "现有文件": _find_media(chapter_dir, "image", shot),
            "_source": "bad_shots",
        })

    # 按镜号排序（空镜号排最后），同镜号的自动待办在前
    rows.sort(key=lambda r: (str(r["镜号"]) == "", str(r["镜号"]).zfill(6), r["_source"]))
    return chapter_dir, rows


# ================================================================ 导出
def export(projects_dir, name, chapter):
    chapter_dir, rows = collect(projects_dir, name, chapter)
    if not rows:
        return chapter_dir, 0, None, None

    out_dir = chapter_dir / "manual_todo"
    out_dir.mkdir(parents=True, exist_ok=True)

    # ① xlsx（给人填）
    xlsx = out_dir / EXPORT_NAME
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        wb = Workbook()
        ws = wb.active
        ws.title = SHEET_NAME
        ws.append(COLUMNS)
        head_fill = PatternFill("solid", fgColor="E8EEF7")
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = head_fill
        for r in rows:
            ws.append([r[c] for c in COLUMNS])
        widths = [8, 10, 46, 10, 10, 24, 34]
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[chr(64 + i)].width = w
        ws.freeze_panes = "A2"

        # 说明页：怎么填
        help_ws = wb.create_sheet("怎么填")
        help_ws["A1"] = "填表说明"
        help_ws["A1"].font = Font(bold=True, size=14)
        help_ws["A3"] = "1. 只需要填「动作」列（其他列是给你看的信息）"
        help_ws["A4"] = "2. 可选动作："
        r = 5
        for a in ACTIONS:
            help_ws.cell(row=r, column=1, value="· " + a)
            help_ws.cell(row=r, column=2, value=ACTION_HELP[a])
            r += 1
        help_ws.cell(row=r + 1, column=1, value="3. 填完保存，执行：")
        help_ws.cell(row=r + 2, column=1, value="   python -m manju.cli fix %s --chapter %d --import"
                     % (name, chapter))
        help_ws.cell(row=r + 3, column=1, value="4. 人工补的素材放 manual/images、manual/videos 下，命名 shot_001.png")
        help_ws.column_dimensions["A"].width = 60
        help_ws.column_dimensions["B"].width = 60
        wb.save(xlsx)
    except ImportError:
        xlsx = None

    # ② json（给程序/自己看）
    js = out_dir / JSON_NAME
    payload = {
        "project": name,
        "chapter": chapter,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(rows),
        "rows": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
    }
    js.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return chapter_dir, len(rows), xlsx, js


# ================================================================ 导回
def import_decisions(projects_dir, name, chapter, dry_run=False):
    """读回填好的表格，把「动作」应用回原存储。

    Returns: (applied, skipped_rows, messages)
    """
    from manju.core.review import BadShots

    chapter_dir = _chapter_dir(projects_dir, name, chapter)
    src = chapter_dir / "manual_todo" / EXPORT_NAME
    if not src.exists():
        return 0, 0, ["找不到 %s，先跑一次导出：python -m manju.cli fix %s --chapter %d"
                      % (src, name, chapter)]

    rows = _read_table(src)
    bad = BadShots(chapter_dir)
    applied = 0
    ignored = 0
    msgs = []

    for row in rows:
        action = str(row.get("动作") or "").strip()
        if not action:
            ignored += 1
            continue
        if action not in ACTIONS:
            msgs.append("镜 %s：动作「%s」不认识，已忽略（只认 %s）"
                        % (row.get("镜号"), action, " / ".join(ACTIONS)))
            ignored += 1
            continue

        shot = _to_shot(row.get("镜号"))
        reason = str(row.get("备注") or row.get("原因") or "")[:200]
        if shot is None and action != "跳过":
            msgs.append("镜 %s：没有镜号，无法处理" % row.get("镜号"))
            ignored += 1
            continue

        if action == "重跑":
            if not dry_run:
                bad.mark(shot, reason or "人工要求重跑")
            msgs.append("镜 %s → 标记重跑（下次只跑这些镜）" % shot)
            applied += 1
        elif action == "跳过":
            if shot is not None:
                if not dry_run:
                    bad.unmark(shot)
                msgs.append("镜 %s → 取消标记" % shot)
            applied += 1
        else:  # 人工补
            sub = {"image": "images", "video": "videos", "audio": "audio"}.get(
                str(row.get("类型") or ""), "images")
            found = _find_manual(chapter_dir, shot, sub)
            if found:
                if not dry_run:
                    bad.unmark(shot)
                msgs.append("镜 %s → 已找到人工素材 %s，取消自动标记" % (shot, found))
                applied += 1
            else:
                msgs.append("镜 %s → manual/%s 下没找到素材（命名如 shot_%03d.png），未处理"
                            % (shot, sub, shot or 1))
                ignored += 1

    return applied, ignored, msgs


def _read_table(path: Path):
    """读回填好的 xlsx（读不到就用同名 json）。"""
    try:
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        header = [str(c or "").strip() for c in rows[0]]
        out = []
        for r in rows[1:]:
            out.append({header[i]: r[i] for i in range(min(len(header), len(r)))})
        return out
    except ImportError:
        js = path.with_name(JSON_NAME)
        if not js.exists():
            return []
        data = json.loads(js.read_text(encoding="utf-8"))
        return data.get("rows", [])


def _to_shot(v):
    if v in (None, ""):
        return None
    s = str(v).strip()
    if s.isdigit():
        return int(s)
    key = "".join(ch for ch in s if ch.isdigit())
    return int(key) if key else None


def _find_manual(chapter_dir: Path, shot, sub: str):
    if shot is None:
        return ""
    stem = "shot_%03d" % shot
    for ext in (".png", ".jpg", ".mp4", ".mp3", ".wav"):
        p = chapter_dir / "manual" / sub / (stem + ext)
        if p.exists():
            return str(p.relative_to(chapter_dir))
    return ""
