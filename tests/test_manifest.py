# -*- coding: utf-8 -*-
"""素材清单测试：生成 / 对比 / 摘要 / 相对路径。"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core import manifest as mf  # noqa: E402


def _tree(tmp_path):
    root = tmp_path / "assets"
    (root / "sub").mkdir(parents=True)
    (root / "a.png").write_bytes(b"A" * 100)
    (root / "b.png").write_bytes(b"B" * 200)
    (root / "sub" / "c.png").write_bytes(b"A" * 100)  # 与 a 重复
    return root


def test_build_and_summary(tmp_path):
    root = _tree(tmp_path)
    m = mf.build_manifest(root)
    assert m["version"] == mf.MANIFEST_VERSION
    assert len(m["files"]) == 3
    # 路径必须是相对路径（换机器也能用）
    assert all(not f["path"].startswith(str(root)) for f in m["files"])
    assert "sub/c.png" in [f["path"] for f in m["files"]]
    s = mf.manifest_summary(m)
    assert s["files"] == 3
    assert s["dup_groups"] == 1
    assert s["wasted_bytes"] == 100


def test_diff_added_removed_changed(tmp_path):
    root = _tree(tmp_path)
    old = mf.build_manifest(root)

    # 改一个、删一个、加一个
    (root / "b.png").write_bytes(b"B" * 201)
    (root / "sub" / "c.png").unlink()
    (root / "new.png").write_bytes(b"N" * 10)

    new = mf.build_manifest(root)
    d = mf.diff_manifest(old, new)
    assert d["added"] == ["new.png"]
    assert d["removed"] == ["sub/c.png"]
    assert d["changed"] == ["b.png"]
    assert d["same_count"] == 1  # a.png 未变


def test_manifest_roundtrip(tmp_path):
    root = _tree(tmp_path)
    out = tmp_path / "manifest.json"
    summary = mf.manifest_from_dir(root, out)
    assert out.exists() and summary["files"] == 3
    m = mf.read_manifest(out)
    assert len(m["files"]) == 3
    # 文件是合法 JSON 且相对路径
    raw = json.loads(out.read_text(encoding="utf-8"))
    assert any(f["path"] == "a.png" for f in raw["files"])


def test_read_missing_manifest(tmp_path):
    assert mf.read_manifest(tmp_path / "nope.json") == {}
