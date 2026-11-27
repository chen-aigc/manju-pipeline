# -*- coding: utf-8 -*-
"""加「防重复提交」：同项目同集数已经在跑/排队时，拒绝再提交。

为什么需要：
    前端连点、或者两个标签页同时点，会提交出多个一模一样的任务。
    每个任务都会真跑一遍（出图 40 张 = 真金白银），而且是重复劳动。

    现在 create_job 只检查日限额（花太多就拒），不看「是不是已经在跑」。

修法：
    在 manager.submit() 之前扫一遍在跑/排队的任务，
    如果已经有同项目 + 有交集的集数，直接 409 拒绝，
    并在错误信息里告诉用户那个任务的 id（方便去看/取消）。

为什么放在 server 层而不是 JobManager.submit 里：
    JobManager 的 submit 也会被 CLI 和内部调用，
    有时候确实需要「同一个项目跑两遍」（比如强制重跑）。
    接口层做这个拦截更合适 —— 防的是「误操作重复提交」。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")
t = P.read_text(encoding="utf-8")

ANCHOR = """    job = manager.submit(
        project, chapters,"""

CHECK = """    # 防重复提交：同项目 + 集数有交集的任务已经在跑或排队时，直接拒绝。
    #
    # 挡的是「按钮连点」「两个标签页同时点」这类误操作 ——
    # 前端会禁用按钮，但那是尽力而为；真正可靠的是后端这一层。
    # 每个重复任务都是真跑一遍（40 镜真出图），代价不小。
    try:
        with manager._lock:
            for _j in manager.jobs.values():
                if (_j.project or "") != project:
                    continue
                if _j.status not in ("queued", "running", "pending"):
                    continue
                overlap = set(_j.chapters or []) & set(chapters)
                if overlap:
                    raise HTTPException(409, (
                        "《%s》第 %s 集已经有任务在跑了（任务 %s，状态 %s）。"
                        "先等它结束，或者去任务列表里取消它。"
                        % (project,
                           "、".join(str(x) for x in sorted(overlap)),
                           _j.id, _j.status)))
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        # 检查本身出错不能让正常提交失败
        pass

    job = manager.submit(
        project, chapters,"""

if "防重复提交：同项目" in t:
    print("  ⏭ 已存在")
elif ANCHOR in t:
    t = t.replace(ANCHOR, CHECK, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ 已加防重复提交检查")
else:
    print("  ❌ 没匹配到")

# 复查 manager 有没有 _lock
import re
if "manager._lock" in t:
    jt = Path(r"D:\deepseek文件区\manju\src\manju\web\jobs.py").read_text(
        encoding="utf-8")
    if "_lock" in jt:
        print("  ✅ JobManager 有 _lock 可用")
    else:
        print("  ⚠️ JobManager 可能没有 _lock，检查一下")
