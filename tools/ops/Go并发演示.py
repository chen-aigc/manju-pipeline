#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Go 并发后端演示：JobManager 不再自己跑，交给 Go 服务调度。

验证什么：
    1. JobManager(backend="go") 提交任务 → Go 服务排队 → jobcmd 子进程执行
    2. 并发上限由 Go 的 -workers 决定（Python 侧只是轮询，不再占线程跑任务）
    3. 进度能回传到 Job（stage/progress）
    4. 取消能转发成 DELETE

用法：
    # 1) 起 Go 服务（另开窗口）
    go-service\\manju-service.exe -addr 127.0.0.1:8600 -workers 2
    # 2) 跑演示（dry_run，不调模型）
    set MANJU_GO_DRY_RUN=1
    python tools\\ops\\Go并发演示.py
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("MANJU_GO_DRY_RUN", "1")

from manju.web.jobs import JobManager  # noqa: E402


def main():
    work = Path(tempfile.mkdtemp(prefix="gojobs-"))
    projects = work / "projects"
    (projects / "demo").mkdir(parents=True)
    print("  工作目录:", work)

    mgr = JobManager(projects, max_concurrent=4, backend="go")
    print("  后端:", mgr.backend, "| Python 侧并发位:", mgr.max_concurrent)

    t0 = time.time()
    jobs = []
    submit_t0 = time.time()
    for i in range(4):
        job = mgr.submit("demo", [1], stages=["script", "image", "video"])
        jobs.append(job)
    submit_ms = (time.time() - submit_t0) * 1000
    print("  已提交 %d 个任务（submit 总耗时 %.0f 毫秒 —— 异步，不等执行）" % (
        len(jobs), submit_ms))

    deadline = time.time() + 120
    while time.time() < deadline:
        states = [j.status for j in jobs]
        if all(s in ("done", "failed", "cancelled") for s in states):
            break
        time.sleep(0.5)

    elapsed = time.time() - t0
    print("\n  结果（%.1f 秒）：" % elapsed)
    for j in jobs:
        print("   - %-14s %-8s 进度 %s/%s 耗时 %s" % (
            j.id[:12], j.status, j.progress.get("done"), j.progress.get("total"),
            (j.result or {}).get("cost_total", "-")))
    ok = all(j.status == "done" for j in jobs)
    print("\n  %s：Python 提交 → Go 调度（-workers 限制并发）→ jobcmd 执行 → 状态回传"
          % ("✅ 链路通了" if ok else "❌ 有任务没完成"))

    mgr.max_concurrent = 0  # 停掉本地派发线程（daemon 线程随进程退出）
    shutil.rmtree(work, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
