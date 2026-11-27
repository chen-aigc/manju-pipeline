# -*- coding: utf-8 -*-
"""清回收站里的测试数据，保留「试拍」。

为什么只清一部分：
    整个 _trash 里除了测试项目，还有一个「试拍」——
    7 章 598 MB，是《断剑月白》的早期版本，属于真实内容。
    一刀切会把它删掉。

处理方式：
    1. 五个小条目（都是 11-18 23:08 的测试残留）整个删
    2. 94fa75 里除「试拍」外的所有测试项目删掉，保留「试拍」
"""
import shutil
import sys
from pathlib import Path

TRASH = Path(r"D:\deepseek文件区\manju\projects\_trash")
KEEP_IN_94FA = {"试拍"}


def dir_size(p):
    try:
        return sum(f.stat().st_size for f in Path(p).rglob("*") if f.is_file())
    except Exception:  # noqa: BLE001
        return 0


def main(dry=True):
    total_freed = 0

    # ---- 1. 整条删的小条目 ----
    small = [
        "20261118_230828_087965",
        "20261118_230856_8091db",
        "20261118_230923_80e18d",
        "20261118_230938_192987",
        "20261118_234238_e668c0",
    ]
    print("=== 整条删的 ===")
    for name in small:
        p = TRASH / name
        if not p.exists():
            print("  跳过（不存在）：%s" % name)
            continue
        sz = dir_size(p)
        print("  %-40s %7.1f MB" % (name, sz / 1024 / 1024))
        if not dry:
            shutil.rmtree(p, ignore_errors=True)
        total_freed += sz

    # ---- 2. 94fa75 里删测试项目，保留试拍 ----
    big = TRASH / "20261118_233438_94fa75"
    if big.exists():
        print()
        print("=== 94fa75 里的子项 ===")
        for sub in sorted(big.iterdir()):
            if not sub.is_dir():
                continue
            if sub.name in KEEP_IN_94FA:
                print("  %-30s 保留" % sub.name)
                continue
            sz = dir_size(sub)
            print("  %-30s %7.1f MB  删除" % (sub.name, sz / 1024 / 1024))
            if not dry:
                shutil.rmtree(sub, ignore_errors=True)
            total_freed += sz

    print()
    print("%s释放 %.1f MB" % ("将" if dry else "已", total_freed / 1024 / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main(dry=("--dry" in sys.argv)))
