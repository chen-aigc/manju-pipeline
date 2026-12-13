# -*- coding: utf-8 -*-
"""异步 Go 后端测试：submit 立即返回、监控线程收尾、并发不受 Python 限制。

用一个「假 Go 服务」替代真进程：submit 时把 result.json/progress 直接写好，
get 返回 succeeded —— 这样能确定性地验证异步链路（提交/轮询/收尾解耦）。
"""
import json
import sys
import threading
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.web.jobs import JobManager  # noqa: E402


class FakeGoSvc:
    """假 Go 服务：submit 时根据 argv 里的 payload 写结果文件，get 立即返回 succeeded。"""

    def __init__(self, delay=0.0, status="succeeded"):
        self.delay = delay
        self.status = status
        self.submitted = []
        self.lock = threading.Lock()

    def submit(self, name, argv, cwd="", timeout_sec=3600, idem_key=None, trace_id=None):
        with self.lock:
            self.submitted.append({"name": name, "argv": argv, "idem_key": idem_key})
        payload_path = Path(argv[argv.index("--payload") + 1])
        payload = json.loads(payload_path.read_text(encoding="utf-8"))

        def finish():
            time.sleep(self.delay)
            Path(payload["progress_file"]).write_text(
                json.dumps({"stage": "image", "done": 2, "total": 3}) + "\n",
                encoding="utf-8")
            Path(payload["result_file"]).write_text(json.dumps({
                "status": "done", "ok": True, "error": "", "needs_manual": False,
                "results": [{"chapter": 1, "ok": True, "cost": {"total_min_yuan": 2.5}}],
            }), encoding="utf-8")

        threading.Thread(target=finish, daemon=True).start()
        return "go-" + str(len(self.submitted)), True

    def get(self, go_id):
        return {"id": go_id, "status": self.status, "error": ""}

    def cancel(self, go_id):
        return True


def _make_manager(tmp_path, svc):
    projects = tmp_path / "projects"
    (projects / "demo").mkdir(parents=True)
    return JobManager(projects, max_concurrent=1, backend="go", go_service=svc)


def _wait(manager, jobs, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        # 终态 + 已收尾（finished_at 由 _finish_job 写，两者之间有极短窗口）
        if all(j.status in ("done", "failed", "cancelled") and j.finished_at
               for j in jobs):
            return True
        time.sleep(0.05)
    return False


def test_submit_returns_immediately(tmp_path):
    """异步核心：submit 不等待执行，3 个任务在几十毫秒内全部返回。"""
    svc = FakeGoSvc(delay=0.3)
    mgr = _make_manager(tmp_path, svc)
    t0 = time.time()
    jobs = [mgr.submit("demo", [1], stages=["script", "image"]) for _ in range(3)]
    elapsed = time.time() - t0
    assert elapsed < 1.0, f"submit 应立刻返回，实际 {elapsed:.2f}s"
    assert len(jobs) == 3
    assert _wait(mgr, jobs), "监控线程应在超时前收尾"
    assert all(j.status == "done" for j in jobs)
    # 结果与本地路径口径一致
    assert jobs[0].result["cost_total"] == "2.5000"
    assert jobs[0].result["chapters"] == 1


def test_concurrency_not_limited_by_python(tmp_path):
    """Python 侧 max_concurrent=1，但 3 个任务应同时提交给 Go（并发由 Go 决定）。"""
    svc = FakeGoSvc(delay=0.2)
    mgr = _make_manager(tmp_path, svc)
    jobs = [mgr.submit("demo", [1], stages=["script"]) for _ in range(3)]
    # 给提交线程一点时间
    time.sleep(0.3)
    assert len(svc.submitted) == 3, f"应全部提交，实际 {len(svc.submitted)}"
    assert _wait(mgr, jobs)


def test_failure_status_applied(tmp_path):
    svc = FakeGoSvc(delay=0, status="failed")
    mgr = _make_manager(tmp_path, svc)
    job = mgr.submit("demo", [1], stages=["script"])
    # 假服务不写 result.json 时，poll_job 用 Go 状态兜底
    job._cancel.clear()
    assert _wait(mgr, [job]), "失败任务也应进入终态"
    assert job.status == "failed"
    assert job.finished_at


def test_cancel_async(tmp_path):
    svc = FakeGoSvc(delay=0.5)
    mgr = _make_manager(tmp_path, svc)
    job = mgr.submit("demo", [1], stages=["script"])
    time.sleep(0.2)
    job._cancel.set()
    assert _wait(mgr, [job], timeout=10)


def test_local_backend_still_default(tmp_path):
    projects = tmp_path / "projects"
    (projects / "demo").mkdir(parents=True)
    mgr = JobManager(projects, max_concurrent=1)
    assert mgr.backend == "local"
