# -*- coding: utf-8 -*-
"""把「跑一个 Job」交给 Go 服务：Python 侧只负责打包参数、轮询进度、收结果。

为什么单独一个模块：
    web/jobs.py 是调度器，不该混进 HTTP 客户端细节。这里只做一件事：
    给定一个 Job → 生成 payload → 提交 Go → 轮询进度/取消 → 读回 result.json。

契约（与 core/jobcmd.py、go-service 一致）：
    · payload.json / progress.jsonl / result.json 都放在 work_root/jobs/<job_id>/
    · Go 任务用 idem_key = job.id，重复提交不会跑两遍
"""
import json
import os
import time
from pathlib import Path

from ..core.goservice import GoService, GoServiceError

FINAL_STATES = ("succeeded", "failed", "cancelled")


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
        "dry_run": bool(dry_run),
    }


def read_progress(progress_file):
    """读最后一行进度（Go 侧轮询时也只需要最新一条）。"""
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


def run_via_go(job, projects_dir, work_root, on_progress=None, on_state=None,
               poll=0.5, dry_run=False, service=None, timeout_sec=6 * 3600):
    """提交给 Go 执行，轮询到终态后返回 {status, ok, error, results, needs_manual}。

    on_progress(dict) 每发现新进度调用一次；on_state(str) 在 queued/running 变化时调用；
    取消通过 job._cancel 事件触发（会转发成 DELETE /jobs/{id}）。
    """
    svc = service or GoService()
    work_dir = job_work_dir(work_root, job.id)
    payload = build_payload(job, projects_dir, work_dir, dry_run=dry_run)
    payload_path = work_dir / "payload.json"
    payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                            encoding="utf-8")

    argv = [os.environ.get("MANJU_PYTHON") or __import__("sys").executable,
            "-m", "manju.core.jobcmd", "--payload", str(payload_path)]
    go_id, created = svc.submit("job-%s" % job.project, argv,
                                cwd=str(Path(work_root).resolve()),
                                timeout_sec=timeout_sec, idem_key=job.id)
    if on_state:
        on_state("queued" if created else "running")

    last_line = None
    deadline = time.time() + timeout_sec + 60
    while True:
        job_state = svc.get(go_id)
        st = job_state.get("status")
        if on_state:
            on_state(st)
        prog = read_progress(payload["progress_file"])
        if prog and prog != last_line and on_progress:
            last_line = prog
            on_progress(prog)
        if st in FINAL_STATES:
            break
        if job._cancel.is_set():
            try:
                svc.cancel(go_id)
            except GoServiceError:
                pass
        if time.time() > deadline:
            raise TimeoutError("Go 任务 %s 超时未完成" % go_id)
        time.sleep(poll)

    result = None
    try:
        with open(payload["result_file"], "r", encoding="utf-8") as f:
            result = json.load(f)
    except Exception:  # noqa: BLE001
        result = None

    if result is None:
        # 进程崩了/没写结果：用 Go 侧的状态兜底，别丢错误信息
        err = (job_state.get("error") or "").strip()
        result = {"status": "failed", "ok": False,
                  "error": (err or "Go 侧判定失败，但没有写 result.json")[:500],
                  "results": [], "needs_manual": False}

    if st == "cancelled":
        result["status"] = "cancelled"
        result["ok"] = False
    elif st == "failed" and result.get("status") == "done":
        # Go 判定失败但脚本说完成：以进程状态为准（超时被切等情况）
        result["status"] = "failed"
        result["ok"] = False
        result.setdefault("error", job_state.get("error") or "Go 侧判定失败")
    result["go_job_id"] = go_id
    return result
