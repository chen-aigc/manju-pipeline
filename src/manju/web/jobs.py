# -*- coding: utf-8 -*-
"""后台任务队列 v2：优先级 + 动态并发 + 限速。

相比 v1 的改进：
    1. 优先级       high / normal / low（高优先级插队）
    2. 动态并发     按 GPU 和 provider 自动调整，不再硬编码 1
    3. 限速         集成 ratelimit（QPS / 并发 / 日配额）
    4. 公平调度      同优先级 FIFO，低优先级不会饿死（有年龄加成）

设计：
    - 真正的优先级队列 + 调度线程
    - 任务信息落盘 jobs.json，重启后历史还在
    - 排队位置可查询
"""
import json
import os
import threading
import time
import traceback
import uuid
from pathlib import Path

from ..core import atomic
from ..core.orchestrator import Orchestrator
from . import goexec
from ..core.runtime import runtime

# 优先级：数字越大越优先
PRIORITY = {
    "high": 100,
    "normal": 50,
    "low": 10,
}

# 默认并发（可在 config 里覆盖）
DEFAULT_MAX_CONCURRENT = 1


class Job:
    def __init__(self, project, chapters, source_text="", target_shots=40,
                 stages=None, priority="normal", providers=None,
                 owner=""):
        if isinstance(chapters, int):
            chapters = [chapters]
        self.id = uuid.uuid4().hex[:10]
        self.project = project
        self.chapters = list(chapters) or [1]
        self.source_text = source_text
        self.target_shots = int(target_shots or 40)
        self.stages = list(stages) if stages else None
        self.priority = priority if priority in PRIORITY else "normal"
        # 本次任务指定的引擎（None = 用配置默认值）
        self.providers = dict(providers) if providers else None
        # 任务归属：谁提交的。多人协作时用于「只看我的任务」/「只能取消自己的」
        self.owner = str(owner or "")

        self.status = "queued"      # queued/running/done/failed/cancelled/pending/stale
        self.stage = ""
        self.stage_times = {}
        self._stage_t0 = 0.0
        self.progress = {"done": 0, "total": 0}
        self.error = ""
        self.result = {}
        self.results = []           # 每集的结果
        self.created_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.started_at = ""
        self.finished_at = ""
        self.started_ts = 0.0
        self.finished_ts = 0.0
        self.created_ts = time.time()
        self.queue_position = 0     # 0 = 不在排队

        self._cancel = threading.Event()

    @property
    def chapter(self):
        return self.chapters[0] if self.chapters else 1

    @property
    def title(self):
        if len(self.chapters) > 1:
            return f"{self.project} 第{self.chapters[0]}-{self.chapters[-1]}集"
        return f"{self.project} 第{self.chapter}集"

    @property
    def effective_priority(self):
        """有效优先级 = 基础优先级 + 等待时长加成（防饿死）。

        每等 60 秒 +5 分，最多加 50（等于升一档）。
        """
        base = PRIORITY.get(self.priority, 50)
        waited = time.time() - self.created_ts
        bonus = min(50, int(waited / 60.0) * 5)
        return base + bonus

    def to_dict(self):
        now = self.finished_ts or time.time()
        elapsed = (now - self.started_ts) if self.started_ts else 0.0
        return {
            "id": self.id, "project": self.project,
            "chapter": self.chapter,
            "chapters": self.chapters,
            "title": self.title,
            "status": self.status, "stage": self.stage,
            "priority": self.priority,
            "priority_score": self.effective_priority if self.status == "queued" else PRIORITY.get(self.priority, 50),
            "progress": self.progress, "error": self.error,
            "result": self.result, "results": self.results,
            "created_at": self.created_at,
            "started_at": self.started_at, "finished_at": self.finished_at,
            "elapsed": round(elapsed, 1),
            "stage_times": self.stage_times,
            "source_text": self.source_text[:200],
            "target_shots": self.target_shots,
            "queue_position": self.queue_position,
            "providers": self.providers,
            "owner": self.owner,
        }

    def cancel(self):
        self._cancel.set()


class JobManager:
    def __init__(self, projects_dir, max_concurrent=None, backend=None,
                 go_service=None):
        self.projects_dir = Path(projects_dir)
        self.jobs = {}
        self._queue = []            # 等待执行的 job id（优先级排序）
        self._running_ids = []
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._jobs_file = self.projects_dir / "_jobs.json"
        self._save_lock = threading.Lock()
        # 执行后端：local = 本进程线程跑（默认）；go = 交给 go-service 调度。
        # 选 go 之后，并发/超时/取消/重启恢复都由 Go 负责，Python 只轮询结果。
        self.backend = (backend or os.environ.get("MANJU_JOB_BACKEND") or "local").lower()
        self.go_work_root = self.projects_dir / "_go_work"
        self._go_tasks = {}          # job_id → goexec 任务句柄（异步后端用）
        self.go_service = go_service
        # 跨进程同步的持久化层（CLI 也可能读任务列表）
        try:
            from ..core.store import JsonStore
            self._store = JsonStore(self._jobs_file, default=lambda: [])
        except Exception:  # noqa: BLE001
            self._store = None

        # 并发配置
        if max_concurrent is None:
            from .. import config
            max_concurrent = int(getattr(config, "JOB_MAX_CONCURRENT",
                                         DEFAULT_MAX_CONCURRENT) or 1)
        self.max_concurrent = max(1, int(max_concurrent))

        # 限速器
        try:
            from ..core.ratelimit import configure_from_config
            self.limiter = configure_from_config()
        except Exception:  # noqa: BLE001
            self.limiter = None

        self._load()
        self._start_dispatchers()

    # ---------------- 持久化 ----------------
    def _load(self):
        if not self._jobs_file.exists():
            return
        try:
            data = json.loads(self._jobs_file.read_text(encoding="utf-8"))
            for item in data:
                chs = item.get("chapters") or [item.get("chapter") or 1]
                j = Job(item["project"], chs,
                        priority=item.get("priority", "normal"))
                j.id = item["id"]
                j.status = item.get("status", "unknown")
                if j.status in ("running", "queued"):
                    j.status = "stale"
                    j.error = "服务重启，任务中断"
                j.stage = item.get("stage", "")
                j.progress = item.get("progress") or {"done": 0, "total": 0}
                j.result = item.get("result") or {}
                j.results = item.get("results") or []
                j.created_at = item.get("created_at", "")
                j.started_at = item.get("started_at", "")
                j.finished_at = item.get("finished_at", "")
                self.jobs[j.id] = j
        except Exception as exc:  # noqa: BLE001
            print(f"[jobs] 读取历史失败：{exc!r}")

    def _save(self):
        with self._save_lock:
            with self._lock:
                data = [j.to_dict() for j in
                        sorted(self.jobs.values(), key=lambda x: x.created_at,
                               reverse=True)[:100]]
            try:
                self.projects_dir.mkdir(parents=True, exist_ok=True)
                if self._store:
                    self._store.save(data)
                else:
                    atomic.atomic_write_text(
                        self._jobs_file,
                        json.dumps(data, ensure_ascii=False, indent=2))
            except Exception as exc:  # noqa: BLE001
                print(f"[jobs] 保存失败：{exc!r}")

    # ---------------- 调度 ----------------
    def _start_dispatchers(self):
        """按后端起线程：local 起 N 个执行线程；go 起「提交 + 监控」各一个。

        为什么 go 后端不需要 N 个线程：
            并发由 Go 的 worker 数决定，Python 侧只做「提交」和「收尾」，
            提交是毫秒级 HTTP 调用，一个线程足够；收尾由监控线程统一做。
        """
        if self.backend == "go":
            threading.Thread(target=self._submit_loop, name="job-go-submit",
                             daemon=True).start()
            threading.Thread(target=self._monitor_loop, name="job-go-monitor",
                             daemon=True).start()
            return
        for i in range(self.max_concurrent):
            t = threading.Thread(target=self._dispatch_loop,
                                 name=f"job-disp-{i}", daemon=True)
            t.start()

    def _sort_queue(self):
        """按有效优先级排序队列（高的在前）。"""
        self._queue.sort(
            key=lambda jid: (
                -self.jobs[jid].effective_priority if jid in self.jobs else 0,
                self.jobs[jid].created_ts if jid in self.jobs else 0,
            ))

    def _dispatch_loop(self):
        """local 后端：每个线程串行取任务执行。"""
        while True:
            with self._cond:
                while not self._queue:
                    self._cond.wait()
                self._sort_queue()
                job_id = self._queue.pop(0)
                self._running_ids.append(job_id)
            self._refresh_positions()

            job = self.jobs.get(job_id)
            if job is not None:
                if job._cancel.is_set():
                    job.status = "cancelled"
                elif job.status == "queued":
                    self._execute(job)
            with self._cond:
                if job_id in self._running_ids:
                    self._running_ids.remove(job_id)
            self._refresh_positions()
            self._save()

    def _submit_loop(self):
        """go 后端：把队列里的任务提交给 Go，提交完立刻取下一个（不阻塞）。"""
        while True:
            with self._cond:
                while not self._queue:
                    self._cond.wait()
                self._sort_queue()
                job_id = self._queue.pop(0)
            self._refresh_positions()

            job = self.jobs.get(job_id)
            if job is None or job.status != "queued":
                self._save()
                continue
            if job._cancel.is_set():
                job.status = "cancelled"
                self._finish_job(job)
                continue

            job.status = "running"
            job.started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            job.started_ts = time.time()
            try:
                runtime.job_started(job.id, project=job.project,
                                    stages=job.stages or [],
                                    chapters=job.chapters)
            except Exception as exc:  # noqa: BLE001
                print(f"[jobs] runtime 登记失败：{exc!r}")
            self._save()

            try:
                task = goexec.submit_job(job, self.projects_dir,
                                         self.go_work_root,
                                         service=self.go_service)
            except Exception as exc:  # noqa: BLE001
                job.status = "failed"
                job.error = f"提交 Go 服务失败：{exc}"[:500]
                print(f"[jobs] {job.id} 提交失败：{exc!r}")
                self._finish_job(job)
                continue

            with self._cond:
                self._go_tasks[job.id] = task
            print(f"[jobs] {job.id} 已提交 Go（go_id={task['go_id']}）")

    def _monitor_loop(self):
        """go 后端：单个线程轮询所有在跑任务，负责进度回传、取消转发、收尾。"""
        while True:
            with self._cond:
                tasks = list(self._go_tasks.items())
            for job_id, task in tasks:
                job = self.jobs.get(job_id)
                if job is None:
                    with self._cond:
                        self._go_tasks.pop(job_id, None)
                    continue
                if job._cancel.is_set():
                    goexec.cancel_job(task)
                try:
                    info = goexec.poll_job(task)
                except Exception as exc:  # noqa: BLE001
                    msg = str(exc)
                    if "404" in msg:
                        # 对账：Go 侧已经没有这个任务（服务重启且状态没恢复，或索引被清）
                        # 继续重试只会永远 running —— 判失败并写清原因
                        job.status = "failed"
                        job.error = "Go 侧任务不存在（服务重启或状态丢失，已判失败）"[:500]
                        with self._cond:
                            self._go_tasks.pop(job_id, None)
                        self._finish_job(job)
                        print(f"[jobs] {job_id} 对账失败：Go 侧无此任务")
                        continue
                    # 其他错误（连不上、超时）不应把任务判死，下一轮再试
                    print(f"[jobs] 轮询 {job_id} 失败（稍后重试）：{exc!r}")
                    continue

                prog = info.get("progress")
                if prog:
                    job.stage = prog.get("stage") or job.stage
                    job.progress = {"done": int(prog.get("done") or 0),
                                    "total": int(prog.get("total") or job.progress.get("total") or 0)}
                    try:
                        runtime.job_stage(job.id, job.stage,
                                          job.progress["done"], job.progress["total"])
                    except Exception:  # noqa: BLE001
                        pass
                    self._save()

                if info["status"] in goexec.FINAL_STATES:
                    self._apply_result(job, info.get("result"))
                    with self._cond:
                        self._go_tasks.pop(job_id, None)
                    self._finish_job(job)
            time.sleep(0.5)

    def _refresh_positions(self):
        with self._lock:
            self._sort_queue()
            for pos, jid in enumerate(self._queue, 1):
                j = self.jobs.get(jid)
                if j:
                    j.queue_position = pos
            for j in self.jobs.values():
                if j.status != "queued":
                    j.queue_position = 0

    # ---------------- 提交 ----------------
    def submit(self, project, chapters, source_text="", target_shots=40,
               stages=None, priority="normal", providers=None, owner=""):
        job = Job(project, chapters, source_text, target_shots, stages,
                  priority=priority, providers=providers, owner=owner)
        with self._cond:
            self.jobs[job.id] = job
            self._queue.append(job.id)
            self._cond.notify()
        self._refresh_positions()
        self._save()
        return job

    def _execute(self, job):
        """local 后端执行一个任务。

        go 后端不走这里：提交在 _submit_loop，收尾在 _monitor_loop ——
        这样 Python 侧不会为了等一个任务而占住线程。
        """
        if self.backend == "go":
            raise RuntimeError("backend=go 时不应调用 _execute（应走提交/监控线程）")
        job.status = "running"
        job.started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        job.started_ts = time.time()
        try:
            runtime.job_started(job.id, project=job.project,
                                stages=job.stages or [],
                                chapters=job.chapters)
        except Exception as exc:  # noqa: BLE001
            print(f"[jobs] runtime 登记失败：{exc!r}")
        self._save()

        n_ch = len(job.chapters)
        n_st = len(job.stages or ("script", "image", "video", "audio",
                                  "bgm", "edit", "report"))
        job.progress = {"done": 0, "total": n_ch * n_st}

        try:
            res = self._run_local(job, n_ch, n_st)
            self._apply_result(job, res)
        except Exception as exc:  # noqa: BLE001
            job.status = "failed"
            job.error = str(exc)[:500]
            print(f"[jobs] {job.id} 失败：{traceback.format_exc()[-800:]}")
        finally:
            self._finish_job(job)

    def _run_local(self, job, n_ch, n_st):
        """本进程线程里跑 Orchestrator（保留，方便对比与回退）。"""
        all_ok = True
        needs_manual = False
        error = ""
        results = []

        for idx, ch in enumerate(job.chapters):
            if job._cancel.is_set():
                break

            orc = Orchestrator(
                job.project, ch,
                source_text=job.source_text,
                target_shots=job.target_shots,
                providers=dict(job.providers) if job.providers else None,
                project_dir=self.projects_dir / job.project,
                cancel_event=job._cancel,
                on_stage=self._make_progress_cb(job, idx, n_ch, n_st),
            )
            if self.limiter is not None:
                orc.limiter = self.limiter

            try:
                orc.bind_job(job.id)
                from ..core.progress import tracker as _pt
                _pt.start_job(job.id, total_items=n_ch * n_st)
            except Exception:  # noqa: BLE001
                pass

            try:
                res = orc.run(stages=job.stages)
            except Exception as exc:  # noqa: BLE001
                # 熔断触发：说明账号欠费/服务挂了，继续跑下一集只会继续失败。
                from ..core.circuit import CircuitOpen as _CO
                if isinstance(exc, _CO):
                    error = str(exc)[:500]
                    all_ok = False
                    print(f"[jobs] ⚠️ {exc}，中止整个任务")
                    break
                error = f"第{ch}集：{exc}"
                print(f"[jobs] 第{ch}集失败：{traceback.format_exc()[-600:]}")
                all_ok = False
                continue

            one = {
                "chapter": ch,
                "ok": bool(res.ok),
                "video": str(res.video) if res.video else None,
                "report": str(res.report) if res.report else None,
                "cost": (res.ledger.summary() if res.ledger else {}),
                "counts": res.summary().get("counts", {}),
                "todos": len(res.todos),
                "errors": res.errors[:3],
            }
            results.append(one)
            if not res.ok:
                all_ok = False
                if getattr(res, "needs_manual", False):
                    needs_manual = True
            self._save()

        if job._cancel.is_set():
            status = "cancelled"
        elif all_ok:
            status = "done"
        elif needs_manual and all(
                (r.get("ok") or not r.get("errors")) for r in results):
            status = "pending"
        else:
            status = "failed"
        return {"status": status, "results": results, "error": error,
                "needs_manual": needs_manual}

    def _make_progress_cb(self, job, idx, n_ch, n_st):
        """local 后端的阶段进度回调：更新 job.stage/progress 并落盘。"""
        def cb(stage, done, total):
            now = time.time()
            if job._stage_t0:
                prev = job.stage or "?"
                job.stage_times[prev] = round(
                    job.stage_times.get(prev, 0) + (now - job._stage_t0), 1)
            job._stage_t0 = now
            job.stage = stage
            job.progress = {"done": idx * n_st + done,
                            "total": n_ch * n_st}
            try:
                runtime.job_stage(job.id, stage,
                                  idx * n_st + done, n_ch * n_st)
            except Exception:  # noqa: BLE001
                pass
            self._save()
        return cb

    def _apply_result(self, job, res):
        """把执行结果写回 Job —— 本地/Go 两条路径共用，避免两处口径不一致。"""
        res = res or {}
        results = list(res.get("results") or [])
        job.results = results
        if res.get("error"):
            job.error = str(res["error"])[:500]
        status = str(res.get("status") or "failed")
        job.status = status if status in ("done", "failed", "pending", "cancelled") else "failed"

        total_cost = 0
        for r in results:
            try:
                total_cost += float((r.get("cost") or {}).get("total_min_yuan") or 0)
            except (TypeError, ValueError):
                pass
        job.result = {
            "chapters": len(results),
            "cost_total": f"{total_cost:.4f}",
            "results": results,
        }

    def _finish_job(self, job):
        """两条路径共用的收尾：进度追踪器、告警、时间戳、runtime、落盘。"""
        try:
            from ..core.progress import tracker as _pt
            _pt.finish_job(job.id, ok=(job.status == "done"), error=job.error)
        except Exception:  # noqa: BLE001
            pass
        try:
            if job.status in ("failed", "pending"):
                from ..core.alerting import job_alert
                job_alert(job.id, job.project, job.status,
                          job.error or ("等待人工处理" if job.status == "pending" else ""))
        except Exception as exc:  # noqa: BLE001
            print(f"[jobs] 告警发送失败（不影响任务状态）：{exc!r}")
        job.finished_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        job.finished_ts = time.time()
        try:
            runtime.job_finished(job.id)
        except Exception:  # noqa: BLE001
            pass
        self._save()

    # ---------------- 查询 ----------------
    def get(self, job_id):
        return self.jobs.get(job_id)

    def delete(self, job_id):
        """删除一条任务记录（内存 + 磁盘）。

        正在跑的不能删 —— 先取消，等它停下来再删。
        返回 (ok, reason)。
        """
        with self._lock:
            j = self.jobs.get(job_id)
            if j is None:
                return False, "任务不存在"
            if j.status in ("queued", "running", "pending"):
                return False, "任务还在跑，先取消再删"
            del self.jobs[job_id]
            # _running_ids 是 list 不是 set，用 discard 会 AttributeError
            if job_id in self._running_ids:
                self._running_ids.remove(job_id)
        self._save()
        return True, ""

    def list(self, limit=50):
        with self._lock:
            items = sorted(self.jobs.values(), key=lambda x: x.created_at,
                           reverse=True)
            return [j.to_dict() for j in items[:limit]]

    def queue_state(self):
        """当前队列：谁在跑、谁在等、各排第几、优先级。"""
        with self._lock:
            self._sort_queue()
            running = [self.jobs[i].to_dict() for i in self._running_ids
                       if i in self.jobs]
            queued = []
            for pos, jid in enumerate(self._queue, 1):
                j = self.jobs.get(jid)
                if j is None:
                    continue
                d = j.to_dict()
                d["queue_position"] = pos
                queued.append(d)
            return {
                "max_concurrent": self.max_concurrent,
                "running": running,
                "queued": queued,
                "running_count": len(running),
                "queued_count": len(queued),
                "priority_levels": list(PRIORITY.keys()),
                "rate": (self.limiter.status() if self.limiter else {}),
            }

    @property
    def _running(self):
        """兼容旧代码：当前运行中的任务数。"""
        return len(self._running_ids)

    def cancel(self, job_id):
        with self._cond:
            j = self.jobs.get(job_id)
            if not j:
                return False, "任务不存在"
            if j.status not in ("queued", "running"):
                return False, f"任务已结束（{j.status}）"

            j.cancel()
            if j.status == "queued" and job_id in self._queue:
                self._queue.remove(job_id)
                j.queue_position = 0
            j.status = "cancelled"
            try:
                runtime.job_finished(job_id)
            except Exception:  # noqa: BLE001
                pass
        self._refresh_positions()
        self._save()
        return True, "已请求取消"

    # ---------------- 优先级调整 ----------------
    def set_priority(self, job_id, priority):
        """调整排队中任务的优先级。"""
        if priority not in PRIORITY:
            return False, f'未知优先级：{priority}（可选：{", ".join(PRIORITY.keys())}）'
        with self._cond:
            j = self.jobs.get(job_id)
            if not j:
                return False, "任务不存在"
            if j.status != "queued":
                return False, f"只能调整排队中的任务（当前：{j.status}）"
            j.priority = priority
            self._refresh_positions()
        self._save()
        return True, f"已调整为 {priority}"

    def set_max_concurrent(self, n):
        """动态调整并发数（只影响新启动的调度线程）。"""
        n = max(1, min(8, int(n)))
        old = self.max_concurrent
        self.max_concurrent = n
        # 新增调度线程
        for i in range(old, n):
            t = threading.Thread(target=self._dispatch_loop,
                                 name=f"job-disp-{i}", daemon=True)
            t.start()
        self._save()
        return True, f"并发数 {old} -> {n}（新加 {max(0, n - old)} 个调度线程）"
