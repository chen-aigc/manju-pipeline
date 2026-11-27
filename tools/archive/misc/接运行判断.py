# -*- coding: utf-8 -*-
"""把 runtime 注册表接进 jobs.py 和 rollback_guard.py。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

changes = []

# ============ 1. jobs.py：任务开始/结束/阶段时登记 ============
P1 = r'D:\deepseek文件区\manju\src\manju\web\jobs.py'
t1 = io.open(P1, encoding='utf-8').read()

# 1a. 导入
OLD_IMP = '''from ..core import atomic
from ..core.orchestrator import Orchestrator'''
NEW_IMP = '''from ..core import atomic
from ..core.orchestrator import Orchestrator
from ..core.runtime import runtime'''
if OLD_IMP in t1:
    t1 = t1.replace(OLD_IMP, NEW_IMP, 1)
    changes.append("jobs.py 导入 runtime")

# 1b. _execute 开头登记
OLD_EX = '''    def _execute(self, job):
        job.status = "running"
        job.started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        job.started_ts = time.time()
        self._save()'''
NEW_EX = '''    def _execute(self, job):
        job.status = "running"
        job.started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        job.started_ts = time.time()

        # 登记到全局注册表（供回滚判断等使用）
        try:
            runtime.job_started(job.id, project=job.project,
                                stages=job.stages or [],
                                chapters=job.chapters)
        except Exception:  # noqa: BLE001
            pass

        self._save()'''
if OLD_EX in t1:
    t1 = t1.replace(OLD_EX, NEW_EX, 1)
    changes.append("jobs.py 登记任务开始")

# 1c. _execute 结束注销（finally 里）
OLD_FIN = '''        finally:
            job.finished_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            job.finished_ts = time.time()
            self._save()'''
NEW_FIN = '''        finally:
            job.finished_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            job.finished_ts = time.time()
            try:
                runtime.job_finished(job.id)
            except Exception:  # noqa: BLE001
                pass
            self._save()'''
if OLD_FIN in t1:
    t1 = t1.replace(OLD_FIN, NEW_FIN, 1)
    changes.append("jobs.py 注销任务")

# 1d. 进度回调里同步阶段
OLD_CB = '''            job._stage_t0 = now
            job.stage = stage
            job.progress = {"done": idx * n_st + done,
                            "total": n_ch * n_st}
            self._save()'''
NEW_CB = '''            job._stage_t0 = now
            job.stage = stage
            job.progress = {"done": idx * n_st + done,
                            "total": n_ch * n_st}
            try:
                runtime.job_stage(job.id, stage,
                                  idx * n_st + done, n_ch * n_st)
            except Exception:  # noqa: BLE001
                pass
            self._save()'''
if OLD_CB in t1:
    t1 = t1.replace(OLD_CB, NEW_CB, 1)
    changes.append("jobs.py 同步阶段进度")

# 1e. 取消时也注销
OLD_CANCEL = '''            j.cancel()
            if j.status == "queued" and job_id in self._queue:
                self._queue.remove(job_id)
                j.queue_position = 0
            j.status = "cancelled"'''
NEW_CANCEL = '''            j.cancel()
            if j.status == "queued" and job_id in self._queue:
                self._queue.remove(job_id)
                j.queue_position = 0
            j.status = "cancelled"
            try:
                runtime.job_finished(job_id)
            except Exception:  # noqa: BLE001
                pass'''
if OLD_CANCEL in t1:
    t1 = t1.replace(OLD_CANCEL, NEW_CANCEL, 1)
    changes.append("jobs.py 取消时注销")

io.open(P1, 'w', encoding='utf-8').write(t1)

# ============ 2. rollback_guard.py：改用 runtime ============
P2 = r'D:\deepseek文件区\manju\src\manju\core\rollback_guard.py'
t2 = io.open(P2, encoding='utf-8').read()

OLD_RJ = '''def _running_jobs():
    """正在运行的任务 id 列表。"""
    try:
        from ..web import jobs as _jobs
        # web.jobs 里 manager 是模块级单例
        mgr = getattr(_jobs, "manager", None)
        if mgr is None:
            return []
        # 从 JobManager 内部拿
        with mgr._lock:
            return list(mgr._running_ids)
    except Exception:  # noqa: BLE001
        return []'''

NEW_RJ = '''def _running_jobs():
    """正在运行的任务 id 列表（从全局注册表查）。"""
    try:
        from .runtime import runtime
        return runtime.running_jobs()
    except Exception:  # noqa: BLE001
        return []


def _running_desc():
    """运行中任务的描述文本。"""
    try:
        from .runtime import runtime
        return runtime.describe()
    except Exception:  # noqa: BLE001
        return "有任务运行中"'''

if OLD_RJ in t2:
    t2 = t2.replace(OLD_RJ, NEW_RJ, 1)
    changes.append("rollback_guard 用 runtime")

# 所有 job_running 阻断信息加上详情
OLD_B1 = '''    # 4. 任务运行中
    running = _running_jobs()
    if running:
        r.block("job_running",
                "有 %d 个任务正在运行，请先等待或取消" % len(running),
                count=len(running))'''
NEW_B1 = '''    # 4. 任务运行中
    running = _running_jobs()
    if running:
        r.block("job_running",
                "%s，请先等待完成或取消后再回滚" % _running_desc(),
                count=len(running), jobs=running[:5])'''
if OLD_B1 in t2:
    t2 = t2.replace(OLD_B1, NEW_B1, 1)
    changes.append("剧本回滚阻断信息")

OLD_B2 = '''    # 5. 任务运行中
    running = _running_jobs()
    if running:
        r.block("job_running",
                "有 %d 个任务正在运行" % len(running), count=len(running))'''
NEW_B2 = '''    # 5. 任务运行中
    running = _running_jobs()
    if running:
        r.block("job_running",
                "%s，请先等待完成或取消" % _running_desc(),
                count=len(running), jobs=running[:5])'''
if OLD_B2 in t2:
    t2 = t2.replace(OLD_B2, NEW_B2, 1)
    changes.append("镜头还原阻断信息")

OLD_B3 = '''    # 3. 任务运行中
    running = _running_jobs()
    if running:
        r.block("job_running",
                "有 %d 个任务正在运行" % len(running), count=len(running))'''
NEW_B3 = '''    # 3. 任务运行中
    running = _running_jobs()
    if running:
        r.block("job_running",
                "%s，请先等待完成或取消" % _running_desc(),
                count=len(running), jobs=running[:5])'''
if OLD_B3 in t2:
    t2 = t2.replace(OLD_B3, NEW_B3, 1)
    changes.append("快照还原阻断信息")

io.open(P2, 'w', encoding='utf-8').write(t2)

print("修改:")
for c in changes:
    print("  -", c)
