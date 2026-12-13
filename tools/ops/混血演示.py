#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""混血链路演示：Python 提交 → Go 调度执行 → Python 收结果。

为什么要这个脚本：
    「把管线拆成 Go + Python」最怕的是只在纸面上拆。这个脚本用一条真实链路证明：
    Python 侧只负责描述「跑什么」，Go 侧负责并发/超时/取消，结果结构对得上。

用法：
    # 1) 先起服务（另开一个窗口）
    go-service\\manju-service.exe -addr 127.0.0.1:8600 -workers 2
    # 2) 跑演示
    python tools\\ops\\混血演示.py
    # 指定服务地址
    set MANJU_GO_SERVICE=http://127.0.0.1:8600
"""
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from manju.core.goservice import GoService, GoServiceError  # noqa: E402

PY = sys.executable


def main():
    svc = GoService()
    print("  服务地址:", svc.base_url)
    try:
        print("  健康检查:", svc.health())
    except GoServiceError as exc:
        print("  ❌ 连不上 Go 服务：", exc)
        print("     先起服务：go-service\\manju-service.exe -addr 127.0.0.1:8600")
        return 1

    print("\n  ── 演示 1：并发跑 3 个任务，看 worker 是否真的并行 ──")
    ids = []
    t0 = time.time()
    for i in range(3):
        jid, created = svc.submit(
            "demo-%d" % i,
            [PY, "-c", "import time; time.sleep(1.2); print('task %d done')" % i],
            timeout_sec=30,
        )
        ids.append(jid)
    print("  已提交:", ids)
    done = [svc.wait(j, poll=0.2, timeout=60) for j in ids]
    elapsed = time.time() - t0
    for j in done:
        print("   - %-10s %-10s %s" % (j["id"], j["status"], j["stdout"].strip()))
    print("  总耗时 %.1f 秒（串行应该 ≥3.6 秒，2 worker 约 2.4 秒）" % elapsed)

    print("\n  ── 演示 2：幂等提交（同 idem_key 不重复跑）──")
    a, created_a = svc.submit("idem", [PY, "-c", "print('only once')"], idem_key="demo-idem")
    svc.wait(a, poll=0.2)
    b, created_b = svc.submit("idem", [PY, "-c", "print('should not run')"], idem_key="demo-idem")
    print("  第一次 created=%s，第二次 created=%s，id 相同=%s" % (created_a, created_b, a == b))

    print("\n  ── 演示 3：超时被 Go 侧切断 ──")
    slow, _ = svc.submit("slow", [PY, "-c", "import time; time.sleep(10)"], timeout_sec=2)
    job = svc.wait(slow, poll=0.2, timeout=30)
    print("  状态=%s 错误=%s" % (job["status"], job.get("error")))

    print("\n  ✅ 链路通了：Python（编排）→ Go（调度/超时/幂等）→ Python（收结果）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
