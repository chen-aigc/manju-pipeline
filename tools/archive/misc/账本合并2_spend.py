# -*- coding: utf-8 -*-
"""账本合并第 2 步：spend.py 的查询改成从 usage.db 聚合。

老逻辑是读 spend.json 里的 _shots / _jobs / _daily。
新逻辑直接从 usage.db 按 job_id / shot / day 聚合。

spend.json 不再写入（写入端在第 3 步里从 orchestrator 删掉）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\spend.py")
t = P.read_text(encoding="utf-8")
n = 0


def rep(old, new, label):
    global t, n
    if old not in t:
        print("  ❌ %s" % label)
        return
    t = t.replace(old, new, 1)
    n += 1
    print("  ✅ %s" % label)


# ---------- 1. add_shot_cost / add_job_cost → 空操作 ----------
rep('''    # ---------------- 记录 ----------------
    def add_shot_cost(self, job_id, shot_id, kind, amount):
        """记一笔成本。

        Args:
            job_id:  任务 id
            shot_id: 镜头 id（如 shot_017）
            kind:    类型（image / video / audio / bgm / edit）
            amount:  金额（元）
        """
        self._load()
        if not amount or amount <= 0:
            return
        with self._lock:
            self._shots[job_id][shot_id][kind] += float(amount)
            self._jobs[job_id][kind] += float(amount)
            today = time.strftime("%Y-%m-%d")
            self._daily[today] += float(amount)
            self._save()

    def add_job_cost(self, job_id, kind, amount):
        """记一笔不属于具体镜头的成本（如剧本、审计）。"""
        self._load()
        if not amount or amount <= 0:
            return
        with self._lock:
            self._jobs[job_id][kind] += float(amount)
            today = time.strftime("%Y-%m-%d")
            self._daily[today] += float(amount)
            self._save()''',
    '''    # ---------------- 记录（已废弃）----------------
    def add_shot_cost(self, job_id, shot_id, kind, amount):
        """空操作，保留只为兼容老调用。

        账本已经合并到 usage.db：编排器在 _record() 里调
        usage_db.record(stage=..., job_id=..., shot=..., cost_micro=...) 时
        就把这笔账连同任务/镜头/阶段维度一起写进去了，
        这里再写一遍 spend.json 就是重复记账（两本账会越差越远）。
        """
        return

    def add_job_cost(self, job_id, kind, amount):
        """空操作，保留只为兼容老调用。原因见 add_shot_cost。"""
        return''',
    "add_shot_cost / add_job_cost 改空操作")

# ---------- 2. shot_summary / job_summary / daily_summary / all_jobs ----------
rep('''    # ---------------- 查询 ----------------
    def shot_summary(self, job_id, shot_id):
        """单镜头成本。"""
        self._load()
        with self._lock:
            d = dict(self._shots.get(job_id, {}).get(shot_id, {}))
        total = sum(d.values())
        return {
            "shot_id": shot_id,
            "total": round(total, 4),
            "breakdown": {k: round(v, 4) for k, v in d.items()},
        }

    def job_summary(self, job_id):
        """单任务成本。"""
        self._load()
        with self._lock:
            d = dict(self._jobs.get(job_id, {}))
            shots = self._shots.get(job_id, {})
            shot_totals = {sid: round(sum(k.values()), 4)
                           for sid, k in shots.items()}
        total = sum(d.values())
        return {
            "job_id": job_id,
            "total": round(total, 4),
            "breakdown": {k: round(v, 4) for k, v in d.items()},
            "shot_count": len(shot_totals),
            "shots": shot_totals,
            "avg_per_shot": round(total / len(shot_totals), 4)
                            if shot_totals else 0.0,
        }

    def daily_summary(self, days=7):
        """最近 N 天。"""
        self._load()
        with self._lock:
            items = sorted(self._daily.items(), reverse=True)[:days]
        return {
            "today": round(self._daily.get(time.strftime("%Y-%m-%d"), 0), 4),
            "days": [{"date": d, "amount": round(a, 4)} for d, a in items],
            "total": round(sum(a for _, a in items), 4),
        }''',
    '''    # ---------------- 查询（统一走 usage.db）----------------
    @staticmethod
    def _shot_num(shot_id):
        """'shot_017' → 17。解析不了返回 None。"""
        try:
            return int(str(shot_id).replace("shot_", "").lstrip("0") or 0)
        except Exception:  # noqa: BLE001
            return None

    def shot_summary(self, job_id, shot_id):
        """单镜头成本（从 usage.db 聚合）。"""
        from . import usage_db

        n = self._shot_num(shot_id)
        d = usage_db.summary_by_shot(job_id, n) if n is not None else {}
        return {
            "shot_id": shot_id,
            "total": round(float(d.get("total_yuan") or 0), 4),
            "breakdown": d.get("breakdown") or {},
        }

    def job_summary(self, job_id):
        """单任务成本（从 usage.db 聚合）。"""
        from . import usage_db

        d = usage_db.summary_by_job(job_id)
        shots = usage_db.shot_totals_for_job(job_id)
        total = float(d.get("total_yuan") or 0)
        return {
            "job_id": job_id,
            "total": round(total, 4),
            "breakdown": d.get("breakdown") or {},
            "shot_count": len(shots),
            "shots": shots,
            "avg_per_shot": round(total / len(shots), 4) if shots else 0.0,
        }

    def daily_summary(self, days=7):
        """最近 N 天（从 usage.db 聚合）。"""
        from . import usage_db

        return usage_db.summary_by_day(days)''',
    "shot_summary / job_summary / daily_summary 改查 usage.db")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)

# ---------- 3. all_jobs ----------
t = P.read_text(encoding="utf-8")
start = t.find("    def all_jobs(self):")
if start < 0:
    print("  ❌ 没找到 all_jobs")
else:
    # 找函数结束（下一个顶格 def 或者类结束）
    rest = t[start:]
    # 简单办法：从 def all_jobs 开始，到下一个 "    def " 或文件结尾
    nxt = rest.find("\n    def ", 10)
    end = start + nxt if nxt > 0 else len(t)
    NEW_ALL = '''    def all_jobs(self):
        """有过花费记录的任务 id（从 usage.db 查）。"""
        from . import usage_db

        return usage_db.distinct_jobs()'''
    t = t[:start] + NEW_ALL + t[end:]
    P.write_text(t, encoding="utf-8")
    print("  ✅ all_jobs 改查 usage.db")

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ spend.py 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
