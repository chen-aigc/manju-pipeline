# -*- coding: utf-8 -*-
"""清理 _jobs.json 里的测试任务，保留指定项目。

为什么走文件而不是接口：
    jobs.py 只有 cancel()，没有 delete()；
    /api/jobs/{id} 上也没有 DELETE 路由（实测 405）。
    任务记录是纯数据，直接改 _jobs.json 最干净。

必须先停服务再跑：
    服务在跑的时候内存里有一份，改完文件会被内存覆盖回去。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core import atomic

JOBS = Path(r"D:\deepseek文件区\manju\projects\_jobs.json")
KEEP = {"断剑月白"}


def main(dry=False):
    data = json.loads(JOBS.read_text(encoding="utf-8"))
    print("原有 %d 条" % len(data))

    keep = [t for t in data if str(t.get("project")) in KEEP]
    drop = [t for t in data if str(t.get("project")) not in KEEP]

    print("保留 %d 条，删除 %d 条" % (len(keep), len(drop)))
    print()

    print("=== 保留的 ===")
    for t in keep:
        print("  %-12s %-20s %s  %s" % (
            str(t.get("id"))[:12],
            str(t.get("project")),
            str(t.get("status")),
            str(t.get("created_at"))[:19]))

    if dry:
        print("\n=== 试运行，未写入 ===")
        return 0

    atomic.atomic_write_text(
        JOBS, json.dumps(keep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已写入 %s（%d 条）" % (JOBS, len(keep)))
    return 0


if __name__ == "__main__":
    sys.exit(main(dry=("--dry" in sys.argv)))
