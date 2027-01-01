# -*- coding: utf-8 -*-
"""本地工作区体检：找出真正占空间、有安全风险、会拖慢开发的东西。

和仓库体检的区别：
    仓库体检看「推上去是否体面」；
    本地体检看「这台机器上有没有隐患」——磁盘、密钥、残留、备份堆积。
"""
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOTS = {
    "manju": Path(r"D:\deepseek文件区\manju"),
    "求职材料": Path(r"D:\deepseek文件区\求职材料"),
    "_evidence": Path(r"D:\deepseek文件区\_evidence"),
    "github-it-monitor": Path(r"D:\deepseek文件区\github-it-monitor"),
    "_旧项目归档_20270102": Path(r"D:\deepseek文件区\_旧项目归档_20270102"),
}

SKIP = {".git", "node_modules", ".venv", "__pycache__", "venv"}


def dir_size(p: Path, limit=None):
    total = 0
    files = 0
    for root, dirs, names in os.walk(p):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            try:
                fp = Path(root) / n
                total += fp.stat().st_size
                files += 1
            except OSError:
                pass
    return total, files


def main():
    print("=" * 70)
    print("【一】各目录体积")
    print("=" * 70)
    grand = 0
    for name, p in ROOTS.items():
        if not p.exists():
            print("  %-20s 不存在" % name)
            continue
        size, files = dir_size(p)
        grand += size
        print("  %-20s %8.1f MB   %6d 个文件" % (name, size / 1024 / 1024, files))
    print("  %-20s %8.1f MB" % ("合计（不含 .venv/node_modules/.git）", grand / 1024 / 1024))

    # ---------- manju 内部构成 ----------
    print()
    print("=" * 70)
    print("【二】manju 内部各子目录占用 Top 15")
    print("=" * 70)
    m = ROOTS["manju"]
    sizes = []
    for child in m.iterdir():
        if not child.is_dir() or child.name in SKIP:
            continue
        s, f = dir_size(child)
        sizes.append((s, f, child.name))
    for s, f, name in sorted(sizes, reverse=True)[:15]:
        print("  %-24s %8.1f MB  %6d 文件" % (name, s / 1024 / 1024, f))

    # ---------- 大文件 ----------
    print()
    print("=" * 70)
    print("【三】> 50 MB 的文件")
    print("=" * 70)
    big = []
    for name, p in ROOTS.items():
        if not p.exists():
            continue
        for root, dirs, names in os.walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for n in names:
                try:
                    fp = Path(root) / n
                    sz = fp.stat().st_size
                    if sz > 50 * 1024 * 1024:
                        big.append((sz, fp))
                except OSError:
                    pass
    for sz, fp in sorted(big, reverse=True)[:15]:
        print("  %7.1f MB  %s" % (sz / 1024 / 1024, fp))

    # ---------- 残留与备份 ----------
    print()
    print("=" * 70)
    print("【四】残留/备份类文件统计")
    print("=" * 70)
    pats = {
        ".bak* 备份": lambda n: ".bak" in n,
        "__pycache__ 编译缓存": None,
        ".log/.err 日志": lambda n: n.endswith((".log", ".err")),
        "_旧版备份 目录": None,
        "coverage 产物": lambda n: n.startswith(".coverage") or n == "coverage.json",
    }
    stats = defaultdict(lambda: [0, 0])
    for name, p in ROOTS.items():
        if not p.exists():
            continue
        for root, dirs, names in os.walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for d in list(dirs):
                if "备份" in d:
                    stats["_旧版备份 目录"][0] += 1
            for n in names:
                try:
                    sz = (Path(root) / n).stat().st_size
                except OSError:
                    continue
                if ".bak" in n:
                    stats[".bak* 备份"][0] += 1
                    stats[".bak* 备份"][1] += sz
                if n.endswith(".log") or n.endswith(".err"):
                    stats[".log/.err 日志"][0] += 1
                    stats[".log/.err 日志"][1] += sz
                if n.startswith(".coverage") or n == "coverage.json":
                    stats["coverage 产物"][0] += 1
                    stats["coverage 产物"][1] += sz
    for k, (c, sz) in stats.items():
        print("  %-22s %5d 个  %7.1f MB" % (k, c, sz / 1024 / 1024))

    # ---------- 密钥风险 ----------
    print()
    print("=" * 70)
    print("【五】密钥文件（重点看：是否明文、是否在仓库里）")
    print("=" * 70)
    env = m / ".env"
    if env.exists():
        txt = env.read_text(encoding="utf-8", errors="replace")
        keys = [l.split("=")[0].strip() for l in txt.split("\n")
                if "=" in l and not l.strip().startswith("#")
                and any(k in l.upper() for k in ("KEY", "SECRET", "TOKEN", "PASSWORD"))]
        filled = [k for k in keys if re_search(txt, k)]
        print("  .env 存在，%d 条密钥类配置，其中 %d 条有值" % (len(keys), len(filled)))
        print("  有值的键名: %s" % ", ".join(filled[:8]))
    # ACL 检查（是否只有当前用户可读）
    try:
        import subprocess
        out = subprocess.run(["icacls", str(env)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout
        print("  .env 权限（前 4 行）:")
        for line in out.strip().split("\n")[:4]:
            print("     %s" % line.strip()[:100])
    except Exception as e:  # noqa: BLE001
        print("  读取 ACL 失败: %r" % e)


def re_search(txt, key):
    import re
    m = re.search(rf"^{re.escape(key)}\s*=\s*(\S+)", txt, re.M)
    return bool(m and m.group(1).strip())


if __name__ == "__main__":
    main()
