#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""原生指纹 vs Python：**同一算法**（XXH64）对比，避免拿不同算法充数。

红队指出的问题：旧版拿 C++ XXH64 比 Python blake2b，算法成本本来就差一档，
18x 里有多少是语言、多少是算法没拆开。这里两边都用 XXH64（Python 用
python-xxhash 的 C 实现，所以差异来自「遍历/IO/并发」，不是算法）。

用法：
    python tools\\ops\\原生指纹对比.py                 # 合成 250MB 热缓存
    python tools\\ops\\原生指纹对比.py --files 400 --mb 2
    python tools\\ops\\原生指纹对比.py --real D:\\某目录  # 额外测一个真实目录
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

try:
    import xxhash  # 参考实现：同一 XXH64 算法，C 扩展
except ImportError:  # pragma: no cover
    xxhash = None


def make_files(root, n, mb):
    """造测试数据：一半随机、一半重复（制造重复组）。"""
    root.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(42)
    block = rnd.randbytes(1024 * 1024)
    for i in range(n):
        data = block if i % 2 else bytes([i % 256]) + block[: mb * 1024 * 1024 - 1]
        (root / ("f%04d.bin" % i)).write_bytes(data[: mb * 1024 * 1024])
    for i in range(0, n // 4):
        (root / ("copy_%04d.bin" % i)).write_bytes((root / ("f%04d.bin" % (i * 2))).read_bytes())


def python_xxh64(root):
    """纯 Python 遍历 + XXH64（C 扩展加速），作为同算法的 Python 基线。"""
    out = []
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file():
            continue
        h = xxhash.xxh64(seed=0)
        size = 0
        with p.open("rb") as f:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                size += len(chunk)
                h.update(chunk)
        out.append({"path": str(p), "size": size, "hash": "%016x" % h.intdigest()})
    return out


def bench(root, label):
    size_mb = sum(p.stat().st_size for p in Path(root).rglob("*") if p.is_file()) / 1024 / 1024
    rows = list(Path(root).rglob("*"))
    files = sum(1 for p in rows if p.is_file())
    print("\n  ── %s：%d 文件 / %.0f MB ──" % (label, files, size_mb))

    t0 = time.time()
    py_rows = python_xxh64(root)
    py_t = time.time() - t0
    print("  Python + XXH64 (单线程): %6.2f 秒  %6.0f MB/s" % (py_t, size_mb / py_t))

    t0 = time.time()
    nat_rows = native.native_fingerprint(root)
    nat_t = time.time() - t0
    print("  C++ + XXH64 (线程池)   : %6.2f 秒  %6.0f MB/s" % (nat_t, size_mb / nat_t))
    print("  同算法加速比           : %.1fx" % (py_t / max(nat_t, 1e-9)))

    # 交叉验证：两边哈希必须逐文件一致（否则格式或实现有问题）
    py_map = {r["path"]: r["hash"] for r in py_rows}
    nat_map = {r["path"]: r["hash"] for r in nat_rows}
    same = sum(1 for p, h in py_map.items() if nat_map.get(p) == h)
    print("  哈希一致性             : %d/%d" % (same, len(py_map)))
    print("  重复组                 : Python %d / C++ %d" % (
        len(native.duplicates(py_rows)), len(native.duplicates(nat_rows))))
    return py_t, nat_t, same == len(py_map)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", type=int, default=200)
    ap.add_argument("--mb", type=int, default=1)
    ap.add_argument("--real", help="额外测量的真实目录")
    args = ap.parse_args()

    if xxhash is None:
        print("  ❌ 需要 python-xxhash 做同算法基线：pip install xxhash")
        return 1
    if native.find_binary() is None:
        print("  ❌ 没找到 native/bin/fingerprint.exe，先跑 native\\build.bat")
        return 1

    work = Path(tempfile.mkdtemp(prefix="fpbench-"))
    try:
        make_files(work / "files", args.files, args.mb)
        py_t, nat_t, same = bench(work / "files", "合成数据（页缓存热）")
        if args.real:
            bench(Path(args.real), "真实目录")
        ok = nat_t < py_t and same
        print("\n  %s" % ("✅ 同算法下原生更快，且逐文件哈希一致" if ok else "❌ 需要复核"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
