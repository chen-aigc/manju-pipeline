# -*- coding: utf-8 -*-
"""素材包导出 × 指纹：重复检测真的出现在导出结果里。

为什么测这个：
    「接进管线」不能只靠代码里出现 import —— 要有测试证明
    export_pack() 的返回值里带着重复信息、报告文件落了盘。
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core.pack_export import export_pack  # noqa: E402


def _make_chapter(tmp_path, dup=True):
    """最小章节：2 镜 + 图片（可选让两张图内容相同）。"""
    ch = tmp_path / "demo" / "chapter_001"
    (ch / "images").mkdir(parents=True)
    script = {
        "shots": [
            {"index": 1, "duration": 3.0, "scene": "山巅", "narration": "风起"},
            {"index": 2, "duration": 2.0, "scene": "山巅", "narration": "剑鸣"},
        ]
    }
    (ch / "script.json").write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    data = b"\x89PNG\r\n\x1a\n" + b"x" * 512  # 假 PNG：内容相同/不同都可控
    (ch / "images" / "shot_01.png").write_bytes(data)
    (ch / "images" / "shot_02.png").write_bytes(data if dup else data + b"y")
    return ch


def test_export_reports_duplicates(tmp_path):
    ch = _make_chapter(tmp_path, dup=True)
    res = export_pack("demo", 1, chapter_dir=ch, zip_it=False)
    assert res["ok"] is True
    dup = res["duplicates"]
    assert dup is not None, "导出结果里应带重复检测摘要"
    assert dup["files"] >= 2
    assert dup["dup_groups"] == 1, dup
    assert dup["groups"][0]["paths"], "重复组里应有文件名"
    # 报告落盘
    report = ch / "素材包_demo_第01集" / "05_时间轴" / "重复报告.json"
    assert report.exists()
    saved = json.loads(report.read_text(encoding="utf-8"))
    assert saved["dup_groups"] == 1
    # 警告里要提示
    assert any("重复" in w for w in res["warnings"])


def test_export_no_duplicates(tmp_path):
    ch = _make_chapter(tmp_path, dup=False)
    res = export_pack("demo", 1, chapter_dir=ch, zip_it=False)
    assert res["ok"] is True
    dup = res["duplicates"]
    assert dup is not None
    assert dup["dup_groups"] == 0
    assert not any("重复" in w for w in res["warnings"])


def test_export_still_works_without_native(tmp_path, monkeypatch):
    """原生工具不可用时：导出照常，重复检测退回 Python 也得有结论。"""
    ch = _make_chapter(tmp_path, dup=True)
    # 直接把 find_binary 置空，模拟「没编译原生工具」的机器
    monkeypatch.setattr("manju.core.native.find_binary", lambda: None)
    res = export_pack("demo", 1, chapter_dir=ch, zip_it=False)
    assert res["ok"] is True
    dup = res["duplicates"]
    assert dup is not None and dup["engine"] == "python"
    assert dup["dup_groups"] == 1
