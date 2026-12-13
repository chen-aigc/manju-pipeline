# -*- coding: utf-8 -*-
"""Go 并发后端测试：payload 构造、进度解析、状态映射、取消、失败兜底。

策略：
    · 纯逻辑用假 GoService（monkeypatch），不依赖 8600 端口
    · 真链路（真起 Go 服务 + dry_run）放在 test_go_backend_e2e，服务没起就 skip
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core import jobcmd  # noqa: E402
from manju.web import goexec  # noqa: E402


class FakeJob:
    """最小 Job 替身：goexec 只用到这几个字段。"""

    def __init__(self, job_id="j1"):
        import threading

        self.id = job_id
        self.project = "proj"
        self.chapters = [1, 2]
        self.source_text = ""
        self.target_shots = 40
        self.stages = ["script", "image"]
        self.providers = None
        self._cancel = threading.Event()


class FakeService:
    """按脚本依次返回状态的假 Go 服务。"""

    def __init__(self, states, result_writer=None):
        self.states = list(states)
        self.submitted = []
        self.cancelled = []
        self.result_writer = result_writer

    def submit(self, name, argv, cwd="", timeout_sec=3600, idem_key=None, trace_id=None):
        self.submitted.append({"name": name, "argv": argv, "idem_key": idem_key,
                               "cwd": cwd, "timeout_sec": timeout_sec})
        return "go-1", True

    def get(self, go_id):
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        if state in ("succeeded", "failed", "cancelled") and self.result_writer:
            self.result_writer()
        return {"id": go_id, "status": state, "error": ""}

    def cancel(self, go_id):
        self.cancelled.append(go_id)
        return True


def test_build_payload(tmp_path):
    job = FakeJob()
    payload = goexec.build_payload(job, tmp_path, tmp_path / "w")
    assert payload["project"] == "proj"
    assert payload["chapters"] == [1, 2]
    assert payload["progress_file"].endswith("progress.jsonl")
    assert payload["result_file"].endswith("result.json")
    assert payload["dry_run"] is False


def test_run_via_go_success(tmp_path):
    job = FakeJob()
    result_file = tmp_path / "jobs" / job.id / "result.json"

    def write_result():
        result_file.parent.mkdir(parents=True, exist_ok=True)
        result_file.write_text(json.dumps({
            "status": "done", "ok": True, "error": "", "needs_manual": False,
            "results": [{"chapter": 1, "ok": True, "cost": {"total_min_yuan": 1.5}}],
        }), encoding="utf-8")

    svc = FakeService(["queued", "running", "succeeded"], write_result)
    res = goexec.run_via_go(job, tmp_path, tmp_path, service=svc, poll=0.01)
    assert res["status"] == "done" and res["ok"] is True
    assert res["go_job_id"] == "go-1"
    assert svc.submitted[0]["idem_key"] == "j1"
    # payload 文件应该已经写好
    payload = json.loads((tmp_path / "jobs" / job.id / "payload.json").read_text(encoding="utf-8"))
    assert payload["project"] == "proj"


def test_run_via_go_cancel(tmp_path):
    job = FakeJob()
    # 先置取消位：Go 侧第一次返回 running 时就应该转发 DELETE
    job._cancel.set()
    svc = FakeService(["running", "cancelled"])
    res = goexec.run_via_go(job, tmp_path, tmp_path, service=svc, poll=0.02)
    assert res["status"] == "cancelled"
    assert svc.cancelled, "取消应该转发成 DELETE"


def test_run_via_go_failure_without_result(tmp_path):
    job = FakeJob()
    svc = FakeService(["running", "failed"])  # 进程崩了，没写 result.json
    res = goexec.run_via_go(job, tmp_path, tmp_path, service=svc, poll=0.01)
    assert res["status"] == "failed" and res["ok"] is False
    assert res["error"]


def test_read_progress_last_line(tmp_path):
    p = tmp_path / "progress.jsonl"
    p.write_text('{"stage":"script","done":1,"total":4}\n'
                 '{"stage":"image","done":2,"total":4}\n', encoding="utf-8")
    assert goexec.read_progress(p)["stage"] == "image"


def test_jobcmd_dry_run(tmp_path):
    payload = {
        "project": "p", "chapters": [1], "stages": ["script", "image"],
        "progress_file": str(tmp_path / "progress.jsonl"),
        "result_file": str(tmp_path / "result.json"),
        "dry_run": True, "dry_run_delay": 0,
    }
    payload_path = tmp_path / "payload.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    code = jobcmd.main(["--payload", str(payload_path)])
    assert code == 0
    result = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "done" and len(result["results"]) == 1
    lines = (tmp_path / "progress.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2 and json.loads(lines[-1])["done"] == 2


def test_jobcmd_bad_payload(tmp_path):
    payload_path = tmp_path / "p.json"
    payload_path.write_text("{}", encoding="utf-8")  # 缺 project
    code = jobcmd.main(["--payload", str(payload_path)])
    # 写结果文件失败/崩溃都应返回非 0 或 result 里 status=failed
    result_file = tmp_path / "result.json"
    assert code != 0 or (result_file.exists() and
                         json.loads(result_file.read_text(encoding="utf-8"))["status"] == "failed")
