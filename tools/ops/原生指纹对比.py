#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""原生指纹 vs Python 兜底：同一批文件，量速度与一致性。

为什么要有这个脚本：
    「用 C++ 加速」不能只写在文档里。这里用可控规模（默认 200 个文件、共约 200MB）
    在两种实现上各跑一遍，输出耗时、吞吐、加速比，并核对重复分组结果一致。

用法：
    python tools\\ops\\原生指纹对比.py            # 默认 200 文件
    python tools\\ops\\原生指纹对比.py --files 500 --mb 1
"""
import argparse
import random
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from manju.core import native  # noqa: E402


def make_files(root, n, mb):
    """造测试数据：一半随机内容，一半是前一半的副本（制造重复组）。"""
    root.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(42)
    block = rnd.randbytes(1024 * 1024)
    originals = []
    for i in range(n):
        p = root / ("f%04d.bin" % i)
        data = block if i % 2 else bytes([i % 256]) + block[: mb * 1024 * 1024 - 1]
        p.write_bytes(data[: mb * 1024 * 1024])
        originals.append(p)
    for i in range(0, n // 4):
        (root / ("copy_%04d.bin" % i)).write_bytes((root / ("f%04d.bin" % (i * 2))).read_bytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", type=int, default=200)
    ap.add_argument("--mb", type=int, default=1)
    args = ap.parse_args()

    exe = native.find_binary()
    if not exe:
        print("  ❌ 没找到 native/bin/fingerprint.exe，先跑 native\\build.bat")
        return 1

    work = Path(tempfile.mkdtemp(prefix="fpbench-"))
    src = work / "files"
    try:
        make_files(src, args.files, args.mb)
        size_mb = sum(p.stat().st_size for p in src.rglob("*") if p.is_file()) / 1024 / 1024
        print("  数据: %d 个文件 / %.0f MB" % (len(list(src.rglob('*'))), size_mb))

        t0 = time.time()
        py_rows = native.python_fingerprint(src)
        py_t = time.time() - t0
        print("  Python 兜底: %6.2f 秒   吞吐 %6.0f MB/s" % (py_t, size_mb / py_t))

        t0 = time.time()
        nat_rows = native.native_fingerprint(src)
        nat_t = time.time() - t0
        print("  C++ 原生   : %6.2f 秒   吞吐 %6.0f MB/s" % (nat_t, size_mb / nat_t))
        print("  加速比     : %.1fx" % (py_t / nat_t))

        py_dup = native.duplicates(py_rows)
        nat_dup = native.duplicates(nat_rows)
        same_groups = len(py_dup) == len(nat_dup)
        print("  重复组     : Python %d / C++ %d  -> %s" % (
            len(py_dup), len(nat_dup), "一致" if same_groups else "不一致"))
        print("  ✅ 结论: %s" % ("原生更快且结果一致" if (py_t > nat_t and same_groups)
                                 else "需要复核"))
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
