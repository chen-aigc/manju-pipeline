# -*- coding: utf-8 -*-
"""GPU 监控（core/gpu.py）单元测试。

不依赖真实显卡：nvidia-smi 输出用假 _run 注入，后台线程用短间隔 + 轮询等待后停止。
"""
import time
from types import SimpleNamespace

from manju.core import gpu
from manju.core.gpu import GpuInfo, GpuMonitor


class TestRunAndInfo:
    def test_run(self, monkeypatch):
        monkeypatch.setattr(gpu.subprocess, "run",
                            lambda *a, **k: SimpleNamespace(returncode=0, stdout="hi\n"))
        assert gpu._run(["x"]) == "hi\n"
        monkeypatch.setattr(gpu.subprocess, "run",
                            lambda *a, **k: SimpleNamespace(returncode=1, stdout="err"))
        assert gpu._run(["x"]) == ""
        monkeypatch.setattr(gpu.subprocess, "run",
                            lambda *a, **k: SimpleNamespace(returncode=0, stdout=None))
        assert gpu._run(["x"]) == ""
        monkeypatch.setattr(gpu.subprocess, "run",
                            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("超时")))
        assert gpu._run(["x"]) == ""

    def test_gpu_info_to_dict(self):
        g = GpuInfo(index=0, name="RTX 4090", mem_total_mb=24564.0, mem_used_mb=5120.5,
                    mem_free_mb=19443.5, util_pct=78.25, temp_c=65.4, power_w=300.25,
                    processes=[{"pid": "1"}])
        d = g.to_dict()
        assert d["index"] == 0 and d["name"] == "RTX 4090"
        assert d["mem_total_mb"] == 24564.0 and d["mem_used_mb"] == 5120.5
        assert d["mem_pct"] == round(5120.5 / 24564.0 * 100, 1)
        assert d["util_pct"] == round(78.25, 1)
        assert d["temp_c"] == 65.4 and d["power_w"] == round(300.25, 1)
        assert d["processes"] == [{"pid": "1"}]
        assert GpuInfo().to_dict()["mem_pct"] == 0.0


class TestAvailableAndSnapshot:
    def test_init_smi_path(self, monkeypatch):
        monkeypatch.setattr(gpu.shutil, "which", lambda name: "/opt/nvidia-smi")
        m = GpuMonitor(sample_interval=3.0)
        assert m._nvidia_smi == "/opt/nvidia-smi" and m.sample_interval == 3.0
        monkeypatch.setattr(gpu.shutil, "which", lambda name: None)
        assert GpuMonitor()._nvidia_smi == "nvidia-smi"

    def test_available_cached(self, monkeypatch):
        m = GpuMonitor()
        calls = []
        monkeypatch.setattr(gpu, "_run", lambda cmd, timeout=5: calls.append(cmd) or "RTX 4090")
        assert m.available() is True and len(calls) == 1
        assert m.available() is True and len(calls) == 1      # 缓存
        m._available = None
        monkeypatch.setattr(gpu, "_run", lambda cmd, timeout=5: "  ")
        assert m.available() is False
        m2 = GpuMonitor()
        m2._available = True
        assert m2.available() is True

    def test_snapshot_when_unavailable(self, monkeypatch):
        m = GpuMonitor()
        m._available = False
        snap = m.snapshot()
        assert snap["available"] is False and snap["gpus"] == [] and "ts" in snap

    def test_snapshot_parses_gpus_and_processes(self, monkeypatch):
        m = GpuMonitor()
        m._available = True
        m._nvidia_smi = "nvidia-smi"      # 本机可能真有 nvidia-smi，这里固定命令名
        base = "\n".join([
            "0, NVIDIA GeForce RTX 4090, 24564, 5120, 19444, 78, 65, 300.5",
            "1, NVIDIA GeForce RTX 3080, 10240, 1024, 9216, 12, 45, [N/A]",
            "2, N/A, 8192, 0, 8192, 0, 40, N/A",
            "bad-line",
            "x, bad, notnum, 0, 0, 0, 0, 0",
        ])
        procs = "\n".join([
            "GPU-uuid-0, 100, python.exe, 2048",
            "GPU-uuid-0, 101, ffmpeg.exe, 512.5",
            "GPU-uuid-1, 200, python.exe, 0",
            "GPU-uuid-1, 201, chrome.exe, abc",
            "short,line",
        ])
        uuids = "\n".join([
            "0, GPU-uuid-0",
            "1, GPU-uuid-1",
            "2, GPU-uuid-2",
            "3, GPU-uuid-3",
            "bad",
        ])
        outs = iter([base, procs, uuids])
        calls = []

        def fake_run(cmd, timeout=5):
            calls.append(cmd)
            return next(outs)

        monkeypatch.setattr(gpu, "_run", fake_run)
        snap = m.snapshot()
        assert snap["available"] is True
        gpus = snap["gpus"]
        # 名字为 N/A、功耗为 N/A 的卡仍是合法条目；缺列/数值非法的行被跳过
        assert [g["index"] for g in gpus] == [0, 1, 2]
        g0, g1, g2 = gpus
        assert g0["name"] == "NVIDIA GeForce RTX 4090" and g0["mem_pct"] == round(5120 / 24564 * 100, 1)
        assert g0["util_pct"] == 78.0 and g0["power_w"] == 300.5
        assert g1["power_w"] == 0.0                      # [N/A] → 0
        assert g0["processes"] == [{"pid": "100", "name": "python.exe", "mem_mb": 2048.0},
                                   {"pid": "101", "name": "ffmpeg.exe", "mem_mb": 512.5}]
        assert g1["processes"] == [{"pid": "200", "name": "python.exe", "mem_mb": 0.0},
                                   {"pid": "201", "name": "chrome.exe", "mem_mb": 0}]
        assert g2["name"] == "N/A" and g2["power_w"] == 0.0 and g2["processes"] == []
        s = snap["summary"]
        assert s["gpu_count"] == 3
        assert s["mem_total_mb"] == 42996.0 and s["mem_used_mb"] == 6144.0
        assert s["mem_pct"] == round(6144 / 42996 * 100, 1)
        assert s["avg_util_pct"] == 30.0
        assert s["peak_temp_c"] == 65.0
        assert s["power_w"] == 300.5
        assert len(calls) == 3 and all(c[0] == "nvidia-smi" for c in calls)

    def test_summary_empty_and_available_false(self, monkeypatch):
        m = GpuMonitor()
        assert m._summary([]) == {}
        monkeypatch.setattr(gpu, "_run", lambda cmd, timeout=5: "")
        snap = m.snapshot()
        assert snap == {"available": False, "gpus": [], "ts": snap["ts"]}

    def test_snapshot_zero_total_mem(self, monkeypatch):
        m = GpuMonitor()
        m._available = True
        outs = iter(["0, X, 0, 0, 0, 0, 0, 0", "", ""])
        monkeypatch.setattr(gpu, "_run", lambda cmd, timeout=5: next(outs))
        snap = m.snapshot()
        assert snap["gpus"][0]["mem_pct"] == 0.0 and snap["summary"]["mem_pct"] == 0.0


class TestTaskAccounting:
    def _monitor(self, monkeypatch, now):
        m = GpuMonitor()
        m._available = True
        monkeypatch.setattr(gpu.time, "time", lambda: now[0])
        return m

    def test_task_lifecycle(self, monkeypatch):
        now = [100.0]
        m = self._monitor(monkeypatch, now)
        monkeypatch.setattr(m, "snapshot", lambda: {"available": True, "summary": {"avg_util_pct": 50.0, "mem_used_mb": 1024.0}})
        m.start_task("t1")
        assert m.task_usage("t1") == {"wall_seconds": 0.0, "gpu_seconds": 0.0,
                                      "avg_util_pct": 0.0, "peak_mem_mb": 0.0, "samples": 0}
        now[0] = 105.0
        m.sample_task("t1")
        now[0] = 110.0
        m.sample_task("t1")
        usage = m.task_usage("t1")
        assert usage == {"wall_seconds": 10.0, "gpu_seconds": 5.0,
                         "avg_util_pct": 50.0, "peak_mem_mb": 1024.0, "samples": 2}
        now[0] = 120.0
        res = m.stop_task("t1")
        assert res["available"] is True
        assert res["wall_seconds"] == 20.0 and res["gpu_seconds"] == 10.0
        assert res["avg_util_pct"] == 50.0 and res["peak_util_pct"] == 50.0
        assert res["peak_mem_mb"] == 1024.0 and res["samples"] == 2
        assert m.task_usage("t1") is None
        assert m.stop_task("t1") == {"available": False}

    def test_sample_task_guards(self, monkeypatch):
        now = [0.0]
        m = self._monitor(monkeypatch, now)
        # 不可用：直接返回，不写样本
        m._available = False
        m.start_task("t")
        m.sample_task("t")
        assert m._tasks["t"]["n_samples"] == 0
        # 可用但 snapshot 报告不可用
        m._available = True
        monkeypatch.setattr(m, "snapshot", lambda: {"available": False})
        m.sample_task("t")
        assert m._tasks["t"]["n_samples"] == 0
        # 未知任务不报错
        monkeypatch.setattr(m, "snapshot", lambda: {"available": True, "summary": {}})
        m.sample_task("nope")
        # 没有 summary 字段时用默认值 0
        m.sample_task("t")
        assert m._tasks["t"]["n_samples"] == 1
        assert m._tasks["t"]["peak_util"] == 0.0 and m._tasks["t"]["peak_mem_mb"] == 0.0

    def test_peak_tracking_and_sample_truncation(self, monkeypatch):
        now = [0.0]
        m = self._monitor(monkeypatch, now)
        vals = iter([{"available": True, "summary": {"avg_util_pct": 30.0, "mem_used_mb": 500.0}},
                     {"available": True, "summary": {"avg_util_pct": 80.0, "mem_used_mb": 300.0}}])
        monkeypatch.setattr(m, "snapshot", lambda: next(vals))
        m.start_task("t")
        m.sample_task("t")
        m.sample_task("t")
        t = m._tasks["t"]
        assert t["peak_util"] == 80.0 and t["peak_mem_mb"] == 500.0
        assert t["sum_util"] == 110.0 and t["n_samples"] == 2
        # 超过 2000 条样本被截断到 2000
        t["samples"] = [{"ts": i} for i in range(2000)]
        monkeypatch.setattr(m, "snapshot", lambda: {"available": True, "summary": {"avg_util_pct": 1.0, "mem_used_mb": 1.0}})
        m.sample_task("t")
        assert len(t["samples"]) == 2000 and t["samples"][-1]["util"] == 1.0
        assert t["n_samples"] == 3


class TestBackground:
    def test_start_and_stop_background(self, monkeypatch):
        m = GpuMonitor(sample_interval=0.05)
        m._available = True
        seen = []
        monkeypatch.setattr(m, "snapshot", lambda: {"available": True, "summary": {"avg_util_pct": 10.0, "mem_used_mb": 2.0}})
        m.start_task("t1")
        m.start_background()
        assert m._monitor_thread is not None and m._monitor_thread.name == "gpu-monitor"
        assert m._monitor_thread.daemon is True
        first = m._monitor_thread
        m.start_background()             # 已在跑 → 不重复启线程
        assert m._monitor_thread is first
        deadline = time.time() + 3
        while time.time() < deadline and not m._tasks["t1"]["samples"]:
            time.sleep(0.01)
        assert m._tasks["t1"]["n_samples"] >= 1
        m.stop_background()
        m._monitor_thread.join(timeout=3)
        assert not m._monitor_thread.is_alive()
        # 再启动可正常工作
        m.start_background()
        assert m._monitor_thread is not first and m._monitor_thread.is_alive()
        m.stop_background()
        m._monitor_thread.join(timeout=3)
        assert not m._monitor_thread.is_alive()
        seen.append(1)
        assert seen == [1]

    def test_background_swallows_sample_errors(self, monkeypatch):
        m = GpuMonitor(sample_interval=0.03)
        m.start_task("t1")
        calls = []

        def boom(task_id):
            calls.append(task_id)
            raise RuntimeError("采样炸了")

        monkeypatch.setattr(m, "sample_task", boom)
        m.start_background()
        deadline = time.time() + 2
        while time.time() < deadline and len(calls) < 2:
            time.sleep(0.01)
        m.stop_background()
        m._monitor_thread.join(timeout=3)
        assert len(calls) >= 2 and not m._monitor_thread.is_alive()

    def test_global_singleton(self):
        assert isinstance(gpu.gpu_monitor, GpuMonitor)
