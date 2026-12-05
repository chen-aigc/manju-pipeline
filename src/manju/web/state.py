# -*- coding: utf-8 -*-
"""进程级的共享单例（从 web/server.py 抽出）。

为什么需要它：
    路由拆到 routers/ 之后，多个模块都要用同一个 JobManager。
    如果各模块各自 `JobManager(PROJECTS)`，会变成多个实例 ——
    任务提交在一个实例里、查询在另一个实例里，表现就是「提交了查不到」。
    所以单例必须只有一处创建。

放什么：
    · 有状态、必须唯一的对象（JobManager）

不放什么：
    · 无状态的常量/函数 → 放 paths.py
    · 纯路由相关的缓存（如缩略图）→ 留在对应 router 里
"""
import time

from .jobs import JobManager
from .paths import PROJECTS

# 全局唯一的任务管理器（提交 / 查询 / 取消都走它）
manager = JobManager(PROJECTS)

# ---------------------------------------------------------------- 回滚辅助
def cancel_all_running(wait_seconds=30):
    """取消所有运行中的任务，等它们停下来。

    Returns:
        (ok, msg, cancelled_ids)
    """
    from ..core.runtime import runtime

    ids = runtime.running_jobs()
    if not ids:
        return True, "没有运行中的任务", []

    cancelled = []
    for jid in ids:
        try:
            ok, msg = manager.cancel(jid)
            if ok:
                cancelled.append(jid)
        except Exception as exc:  # noqa: BLE001
            print(f"[回滚] 取消 {jid} 失败：{exc!r}")

    # 等它们真的停下来
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        if not runtime.is_busy():
            return True, f"已取消 {len(cancelled)} 个任务", cancelled
        time.sleep(0.5)

    # 超时了
    still = runtime.running_jobs()
    return False, f"取消超时，仍有 {len(still)} 个任务在跑", cancelled
