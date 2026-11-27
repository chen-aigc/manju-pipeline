# -*- coding: utf-8 -*-
"""修「provider 对象污染 job 字典」导致任务状态写不进磁盘。

现象：
    [store] 保存 _jobs.json 失败：TypeError('Object of type MockScript is not JSON serializable')

根因：
    Orchestrator.p() 会把「插件名字」换成「插件实例」并缓存：

        self._providers[kind] = inst          # 名字 → 对象

    但 self._providers 和 job.providers 是**同一个 dict**：
        jobs.py:  self.providers = dict(providers)    ← 浅拷贝
        jobs.py:  providers=job.providers             ← 传进去
        orchestrator: self._providers = providers or {}   ← 直接引用，没拷贝

    于是缓存插件实例时，顺手把 job.providers 也改了。
    之后 _save() 序列化 job 就崩了 —— 任务是跑完了，但状态没落盘，
    前端一直显示 running。

修法（两处都改，双重保险）：
    1. Orchestrator.__init__ 里拷贝一份，绝不改调用方的 dict
    2. jobs.py 给 Orchestrator 传的时候也拷贝一份
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

n = 0


def rep(path, old, new, label):
    global n
    p = Path(path)
    t = p.read_text(encoding="utf-8")
    if old not in t:
        print("  ❌ %s" % label)
        return
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    n += 1
    print("  ✅ %s" % label)


# ---------- 1. Orchestrator：拷贝一份 ----------
rep(r"D:\deepseek文件区\manju\src\manju\core\orchestrator.py",
    "        self._providers = providers or {}",
    '''        # 拷贝一份再用。p() 会把「插件名字」换成「插件实例」缓存在这里，
        # 如果直接用调用方的 dict，就会把 job.providers 也改掉 ——
        # 那份 dict 是要序列化存盘的，塞进对象之后 _jobs.json 就写不进去了
        # （实测报 "Object of type MockScript is not JSON serializable"）。
        self._providers = dict(providers) if providers else {}''',
    "Orchestrator.__init__ 拷贝 providers")

# ---------- 2. jobs.py：传之前也拷贝 ----------
rep(r"D:\deepseek文件区\manju\src\manju\web\jobs.py",
    "                    providers=job.providers,",
    "                    providers=dict(job.providers) if job.providers else None,",
    "jobs.py 传副本给 Orchestrator")

print()
print("共改 %d 处" % n)
