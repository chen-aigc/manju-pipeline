# -*- coding: utf-8 -*-
"""账本合并第 3 步：_spend 只保留「检查预算告警」，不再写第二本账。

改造前：
    _record()  → usage_db（明细，含任务/镜头/阶段）
    _spend()   → spend.json（同样的维度又记一遍）→ 两本账会越差越远

改造后：
    _record() 负责记；_spend() 只负责「记账完顺便看看有没有超预算」。
    add_shot_cost / add_job_cost 已经改成空操作，这里干脆把调用也删掉，
    省得以后有人以为它俩还在干活。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\orchestrator.py")
t = P.read_text(encoding="utf-8")

OLD = '''    def _spend(self, stage, shot_idx=None, amount=0.0):
        """记一笔成本到全局追踪器，并检查告警。"""
        if not amount or float(amount) <= 0:
            return
        try:
            from .spend import spend
        except Exception as exc:  # noqa: BLE001
            print(f"[成本] 导入 spend 失败：{exc!r}")
            return

        try:
            from .alerting import alerts, cost_alert

            amt = float(amount)
            job_id = self.job_id or "manual"
            shot_id = f"shot_{int(shot_idx):03d}" if shot_idx is not None else None

            if shot_id:
                spend.add_shot_cost(job_id, shot_id, stage, amt)
            else:
                spend.add_job_cost(job_id, stage, amt)

            # 告警（走统一告警系统，带去重）
            spend.load_budget_from_config()'''

NEW = '''    def _spend(self, stage, shot_idx=None, amount=0.0):
        """检查这一笔花完之后有没有超预算（不负责记账）。

        为什么不再在这里记账：
            记账已经在 _record() 里做了 —— 它调 usage_db.record(...)
            把 stage / job_id / shot / cost_micro 一并写进明细库。
            这里原来还会再写一遍 spend.json，等于同一个系统两本账，
            展示层还因此出现过两个对不上的「累计花费」（¥26.85 vs ¥14.12）。
            现在 usage.db 是唯一数据源，这个方法只做告警判断。
        """
        if not amount or float(amount) <= 0:
            return
        try:
            from .spend import spend
        except Exception as exc:  # noqa: BLE001
            print(f"[成本] 导入 spend 失败：{exc!r}")
            return

        try:
            from .alerting import alerts, cost_alert

            job_id = self.job_id or "manual"
            shot_id = f"shot_{int(shot_idx):03d}" if shot_idx is not None else None

            # 告警（走统一告警系统，带去重）
            spend.load_budget_from_config()'''

if "检查这一笔花完之后有没有超预算" in t:
    print("  ⏭ 已改过")
elif OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ _spend 改成只做告警检查")
else:
    print("  ❌ 没匹配到")

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ orchestrator 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
