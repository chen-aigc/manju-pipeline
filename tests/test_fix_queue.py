# -*- coding: utf-8 -*-
"""`manju fix`（人工待办导出/导回）的单元测试。

覆盖：
    · 导出：todos.json + bad_shots.json 合并成一张表，xlsx/json 都生成
    · 导回：重跑 → 标记；跳过 → 取消标记；人工补 → 找到素材就取消标记；未知动作 → 忽略
    · dry-run 不写盘
    · 没导出过就跑 import → 给出可操作的提示
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from manju.core import fix_queue  # noqa: E402
from manju.core.review import BadShots  # noqa: E402


def make_project(tmp_path, todos=None, bad=None):
    ch = tmp_path / "demo" / "chapter_001"
    (ch / "manual_todo").mkdir(parents=True)
    (ch / "images").mkdir(parents=True)
    (ch / "manual" / "images").mkdir(parents=True)
    if todos:
        (ch / "manual_todo" / "todos.json").write_text(
            json.dumps(todos, ensure_ascii=False), encoding="utf-8")
    if bad:
        bs = BadShots(ch)
        for shot in bad:
            bs.mark(shot, "人工标废")
    return tmp_path, ch


def test_export_merges_todos_and_bad_shots(tmp_path):
    projects, ch = make_project(
        tmp_path,
        todos=[{"kind": "image", "shot": 3, "reason": "脸崩了"}],
        bad=[7],
    )
    chapter_dir, count, xlsx, js = fix_queue.export(projects, "demo", 1)

    assert count == 2
    assert chapter_dir == ch
    assert xlsx is not None and xlsx.exists()
    assert js.exists()

    data = json.loads(js.read_text(encoding="utf-8"))
    assert data["count"] == 2
    shots = sorted(str(r["镜号"]) for r in data["rows"])
    assert shots == ["3", "7"]
    # 每一行都要有可填的「动作」列
    assert all("动作" in r for r in data["rows"])


def test_export_empty_project(tmp_path):
    projects, _ = make_project(tmp_path)
    chapter_dir, count, xlsx, js = fix_queue.export(projects, "demo", 1)
    assert count == 0
    assert xlsx is None and js is None


def test_import_rerun_marks_bad(tmp_path):
    projects, ch = make_project(
        tmp_path, todos=[{"kind": "image", "shot": 3, "reason": "脸崩了"}])
    fix_queue.export(projects, "demo", 1)

    xlsx = ch / "manual_todo" / fix_queue.EXPORT_NAME
    _fill_actions(xlsx, {3: "重跑"})

    applied, ignored, msgs = fix_queue.import_decisions(projects, "demo", 1)
    assert applied == 1
    assert ignored == 0
    assert BadShots(ch).shots() == {3}


def test_import_skip_unmarks(tmp_path):
    projects, ch = make_project(tmp_path, bad=[7])
    fix_queue.export(projects, "demo", 1)
    _fill_actions(ch / "manual_todo" / fix_queue.EXPORT_NAME, {7: "跳过"})

    applied, _, _ = fix_queue.import_decisions(projects, "demo", 1)
    assert applied == 1
    assert BadShots(ch).shots() == set()


def test_import_manual_fill_needs_file(tmp_path):
    projects, ch = make_project(tmp_path, bad=[5])
    fix_queue.export(projects, "demo", 1)
    _fill_actions(ch / "manual_todo" / fix_queue.EXPORT_NAME, {5: "人工补"})

    applied, ignored, msgs = fix_queue.import_decisions(projects, "demo", 1)
    # 没放素材 → 不处理，并提示路径
    assert applied == 0 and ignored == 1
    assert any("manual/images" in m for m in msgs)

    # 放上素材后重试 → 处理成功并取消标记
    (ch / "manual" / "images" / "shot_005.png").write_bytes(b"x")
    applied, ignored, msgs = fix_queue.import_decisions(projects, "demo", 1)
    assert applied == 1
    assert BadShots(ch).shots() == set()


def test_import_unknown_action_ignored(tmp_path):
    projects, ch = make_project(tmp_path, bad=[2])
    fix_queue.export(projects, "demo", 1)
    _fill_actions(ch / "manual_todo" / fix_queue.EXPORT_NAME, {2: "随便写点什么"})

    applied, ignored, msgs = fix_queue.import_decisions(projects, "demo", 1)
    assert applied == 0
    assert ignored == 1
    assert any("不认识" in m for m in msgs)


def test_import_without_export_gives_hint(tmp_path):
    projects, _ = make_project(tmp_path)
    applied, ignored, msgs = fix_queue.import_decisions(projects, "demo", 1)
    assert applied == 0
    assert msgs and "--chapter" in msgs[0]


def test_import_dry_run_does_not_write(tmp_path):
    projects, ch = make_project(
        tmp_path, todos=[{"kind": "image", "shot": 3, "reason": "脸崩了"}])
    fix_queue.export(projects, "demo", 1)
    _fill_actions(ch / "manual_todo" / fix_queue.EXPORT_NAME, {3: "重跑"})

    applied, _, _ = fix_queue.import_decisions(projects, "demo", 1, dry_run=True)
    assert applied == 1
    assert BadShots(ch).shots() == set()


# ---------------------------------------------------------------- 工具
def _fill_actions(xlsx: Path, mapping):
    """把「动作」列填进导出的表格（按镜号匹配）。"""
    from openpyxl import load_workbook

    wb = load_workbook(xlsx)
    ws = wb[fix_queue.SHEET_NAME]
    header = [c.value for c in ws[1]]
    i_shot = header.index("镜号") + 1
    i_action = header.index("动作") + 1
    for row in range(2, ws.max_row + 1):
        shot = ws.cell(row=row, column=i_shot).value
        if shot in mapping:
            ws.cell(row=row, column=i_action, value=mapping[shot])
    wb.save(xlsx)
