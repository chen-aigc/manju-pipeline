# -*- coding: utf-8 -*-
"""原生指纹工具测试：Python 兜底、重复分组、原生一致性（没编译则跳过原生部分）。"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core import native  # noqa: E402


def _make_tree(tmp_path):
    # 用子目录隔离：conftest 会在 tmp_path 根目录创建 projects/备份等文件
    root = tmp_path / "tree"
    root.mkdir()
    (root / "a.bin").write_bytes(b"x" * 4096)
    (root / "b.bin").write_bytes(b"x" * 4096)      # 与 a 重复
    (root / "c.bin").write_bytes(b"y" * 8192)      # 不同
    (root / "sub").mkdir()
    (root / "sub" / "a_copy.bin").write_bytes(b"x" * 4096)  # 再一份
    return root


def test_python_fingerprint_groups_duplicates(tmp_path):
    root = _make_tree(tmp_path)
    rows = native.python_fingerprint(root)
    assert len(rows) == 4
    dups = native.duplicates(rows)
    assert len(dups) == 1
    paths = next(iter(dups.values()))
    assert len(paths) == 3
    assert all(p.endswith(".bin") for p in paths)


def test_fingerprint_fallback_without_native(tmp_path, monkeypatch):
    root = _make_tree(tmp_path)
    monkeypatch.setenv("MANJU_NATIVE_BIN", str(tmp_path / "nope.exe"))
    rows = native.fingerprint(root, prefer_native=True)
    assert len(rows) == 4  # 原生不可用时退回 Python，不应报错


def test_report_fields(tmp_path):
    root = _make_tree(tmp_path)
    rep = native.report(root)
    assert rep["files"] == 4
    assert rep["dup_groups"] == 1
    assert rep["wasted_bytes"] == 8192  # 两份副本
    assert rep["engine"] in ("native", "python")


def test_native_binary_matches_python(tmp_path):
    """有编译产物时：原生与 Python 的重复分组必须一致。"""
    exe = native.find_binary()
    if exe is None:
        return  # 没编译就跳过，不让测试依赖构建环境
    root = _make_tree(tmp_path)
    py_rows = native.python_fingerprint(root)
    nat_rows = native.native_fingerprint(root)
    assert nat_rows is not None
    assert len(native.duplicates(nat_rows)) == len(native.duplicates(py_rows))
    assert len(nat_rows) == len(py_rows)


def test_native_json_contract(tmp_path):
    """原生工具输出必须是 {path,size,hash} 三字段的 JSON 行。"""
    exe = native.find_binary()
    if exe is None:
        return
    root = _make_tree(tmp_path)
    rows = native.native_fingerprint(root)
    assert rows
    for r in rows:
        assert set(r) == {"path", "size", "hash"}
        assert len(r["hash"]) == 16
        json.dumps(r)  # 可序列化


def test_xxh64_selftest_vectors():
    """XXH64 必须对得上 python-xxhash 的权威值（红队要求的标准向量）。"""
    import subprocess

    exe = native.find_binary()
    if exe is None:
        return
    proc = subprocess.run([str(exe), "--selftest"], capture_output=True)
    assert proc.returncode == 0, proc.stdout.decode("utf-8", "replace") + proc.stderr.decode()
    assert b"7/7 ok" in proc.stdout


def test_unicode_and_emoji_filenames(tmp_path):
    """文件名含中文/emoji 时不能崩（std::filesystem 曾抛 illegal byte sequence）。"""
    import subprocess

    exe = native.find_binary()
    if exe is None:
        return
    root = tmp_path / "uni"
    root.mkdir()
    (root / "中文素材.txt").write_bytes(b"hello")
    (root / "emoji-🐟.txt").write_bytes(b"hello")  # 与上一条内容相同，应同 hash
    proc = subprocess.run([str(exe), "--root", str(root), "--jobs", "2"],
                          capture_output=True)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-400:]
    lines = [ln for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2, "两个文件都应被扫到"
    hashes = {json.loads(ln)["hash"] for ln in lines}
    assert len(hashes) == 1, "同内容必须同 hash"
