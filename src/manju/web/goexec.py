# -*- coding: utf-8 -*-
"""Go 服务调用层：把「一个 Job」变成可提交、可轮询、可取消的异步任务。

为什么拆成 submit / poll / cancel 三个原语：
    同步版（run_via_go）要在一个线程里等到结束；彻底异步之后，
    提交和收尾发生在不同线程，必须能分开调用，否则又会占住线程。

约定（与 core/jobcmd.py、go-service 一致）：
    · payload.json / progress.jsonl / result.json 都放在 work_root/jobs/<job_id>/
    · Go 任务用 idem_key = job.id，重复提交不会跑两遍
"""
import json
import os
import sys
import time
from pathlib import Path

from ..core.goservice import GoService, GoServiceError

FINAL_STATES = ("succeeded", "failed", "cancelled")
DEFAULT_TIMEOUT = 6 * 3600


def job_work_dir(work_root, job_id):
    """给一个任务分配独立工作目录（payload/进度/结果都放这里）。"""
    d = Path(work_root) / "jobs" / job_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def build_payload(job, projects_dir, work_dir, dry_run=False):
    """把 Job 转成 jobcmd 认识的 payload。"""
    # 演练开关：没有模型 key 时用它验证「Python → Go → jobcmd」整条链路
    dry_run = bool(dry_run) or os.environ.get("MANJU_GO_DRY_RUN") == "1"
    return {
        "job_id": job.id,
        "project": job.project,
        "chapters": list(job.chapters),
        "source_text": job.source_text or "",
        "target_shots": job.target_shots,
        "stages": list(job.stages) if job.stages else None,
        "providers": dict(job.providers) if job.providers else None,
        "projects_dir": str(projects_dir),
        "progress_file": str(Path(work_dir) / "progress.jsonl"),
        "result_file": str(Path(work_dir) / "result.json"),
        "dry_run": dry_run,
    }


def read_progress(progress_file):
    """读最后一行进度（轮询时也只需要最新一条）。"""
    try:
        with open(progress_file, "r", encoding="utf-8") as f:
            last = None
            for line in f:
                line = line.strip()
                if line:
                    last = line
        return json.loads(last) if last else None
    except Exception:  # noqa: BLE001
        return None


def _read_result(path):
    """读 jobcmd 写的 result.json；不存在/损坏返回 None（由调用方用 Go 状态兜底）。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def submit_job(job, projects_dir, work_root, service=None, dry_run=False,
               timeout_sec=DEFAULT_TIMEOUT):
    """提交任务，立即返回 task 句柄（不等执行）。

    返回的 dict 会被 JobManager 存起来，供 monitor 线程轮询与取消。
    """
    svc = service or GoService()
    work_dir = job_work_dir(work_root, job.id)
    payload = build_payload(job, projects_dir, work_dir, dry_run=dry_run)
    payload_path = work_dir / "payload.json"
    payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                            encoding="utf-8")

    argv = [os.environ.get("MANJU_PYTHON") or sys.executable,
            "-m", "manju.core.jobcmd", "--payload", str(payload_path)]
    go_id, created = svc.submit("job-%s" % job.project, argv,
                                cwd=str(Path(work_root).resolve()),
                                timeout_sec=timeout_sec, idem_key=job.id,
                                trace_id=job.id)
    return {"service": svc, "go_id": go_id, "payload": payload,
            "work_dir": work_dir, "created": created, "timeout_sec": timeout_sec}


def poll_job(task, job=None):
    """轮询一次：返回 {status, progress, result}（result 只在终态时有值）。"""
    svc = task["service"]
    state = svc.get(task["go_id"])
    status = state.get("status")
    progress = read_progress(task["payload"]["progress_file"])
    result = None
    if status in FINAL_STATES:
        result = _read_result(task["payload"]["result_file"])
        if result is None:
            err = (state.get("error") or "").strip()
            result = {"status": "failed", "ok": False,
                      "error": (err or "Go 侧判定失败，但没有写 result.json")[:500],
                      "results": [], "needs_manual": False}
        if status == "cancelled":
            result["status"] = "cancelled"
            result["ok"] = False
        elif status == "failed" and result.get("status") == "done":
            result["status"] = "failed"
            result["ok"] = False
            result.setdefault("error", state.get("error") or "Go 侧判定失败")
        result["go_job_id"] = task["go_id"]
    return {"status": status, "progress": progress, "result": result,
            "error": (state.get("error") or "")[:500]}


def cancel_job(task):
    """请求取消；任务已结束会抛 GoServiceError，这里吞掉并返回 False。"""
    try:
        task["service"].cancel(task["go_id"])
        return True
    except GoServiceError:
        return False


def run_via_go(job, projects_dir, work_root, on_progress=None,
               poll=0.5, dry_run=False, service=None, timeout_sec=DEFAULT_TIMEOUT):
    """同步版（保留给脚本/测试用）：提交并等到终态，返回 result。"""
    task = submit_job(job, projects_dir, work_root, service=service,
                      dry_run=dry_run, timeout_sec=timeout_sec)
    last = None
    deadline = time.time() + timeout_sec + 60
    while True:
        info = poll_job(task)
        if info["progress"] and info["progress"] != last and on_progress:
            last = info["progress"]
            on_progress(info["progress"])
        if info["status"] in FINAL_STATES:
            return info["result"]
        if job._cancel.is_set():
            cancel_job(task)
        if time.time() > deadline:
            raise TimeoutError("Go 任务 %s 超时未完成" % task["go_id"])
        time.sleep(poll)
