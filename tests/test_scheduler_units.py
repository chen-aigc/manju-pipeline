# -*- coding: utf-8 -*-
"""定时批处理（scheduler.py）单元测试。

pipeline.run_full、notify、sleep 全部 mock；项目目录只建在 tmp_path。
"""
import time as real_time
import types

import pytest

from manju import config, scheduler


class _Stop(Exception):
    """在守护循环测试里打断死循环。"""


class TestRunBatch:
    def test_missing_projects_dir(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path / "nope")
        assert scheduler.run_batch() is None
        assert "没有 projects 目录" in capsys.readouterr().out

    def test_processes_pending_projects(self, monkeypatch, tmp_path, capsys):
        root = tmp_path / "projects"
        for name in ("有任务", "空任务", "无标记"):
            (root / name).mkdir(parents=True)
        (root / "有任务" / "pending.txt").write_text("主题一\n\n主题二\n", encoding="utf-8")
        (root / "空任务" / "pending.txt").write_text("\n  \n", encoding="utf-8")

        class FakeMemory:
            def __init__(self):
                self.data = {"plot": {"chapter": 2}}

        class FakeProject:
            def __init__(self, name):
                self.name = name
                self.dir = root / name
                self.memory = FakeMemory()

        runs = []

        def fake_run_full(name, topic, ch, mock=False):
            runs.append((name, topic, ch, mock))
            return "out.mp4"

        sends = []
        monkeypatch.setattr(config, "PROJECTS_DIR", root)
        monkeypatch.setattr(scheduler.pipeline, "Project", FakeProject)
        monkeypatch.setattr(scheduler.pipeline, "run_full", fake_run_full)
        monkeypatch.setattr(scheduler.notify, "send", lambda *a, **k: sends.append((a, k)))
        monkeypatch.setattr(scheduler.notify, "fail_card", lambda *a, **k: sends.append(("fail", a, k)))

        scheduler.run_batch(mock=True)
        out = capsys.readouterr().out
        assert runs == [("有任务", "主题一", 3, True), ("有任务", "主题二", 3, True)]
        assert "共 3 个项目" in out and "2 集待生成" in out and "完成：out.mp4" in out
        # 处理完删 pending；空任务只删标记不调用 run_full
        assert not (root / "有任务" / "pending.txt").exists()
        assert not (root / "空任务" / "pending.txt").exists()
        assert sends[-1][0][0] == "批处理完成"

    def test_failure_notifies_and_continues(self, monkeypatch, tmp_path, capsys):
        root = tmp_path / "projects"
        (root / "剧A").mkdir(parents=True)
        (root / "剧A" / "pending.txt").write_text("会失败\n会成功\n", encoding="utf-8")

        class FakeMemory:
            def __init__(self):
                self.data = {"plot": {"chapter": 0}}

        class FakeProject:
            def __init__(self, name):
                self.dir = root / name
                self.memory = FakeMemory()

        calls = []

        def fake_run_full(name, topic, ch, mock=False):
            calls.append((topic, ch, mock))
            if topic == "会失败":
                raise RuntimeError("炸了")
            return "ok.mp4"

        fails = []
        sends = []
        monkeypatch.setattr(config, "PROJECTS_DIR", root)
        monkeypatch.setattr(scheduler.pipeline, "Project", FakeProject)
        monkeypatch.setattr(scheduler.pipeline, "run_full", fake_run_full)
        monkeypatch.setattr(scheduler.notify, "send", lambda *a, **k: sends.append(a))
        monkeypatch.setattr(scheduler.notify, "fail_card", lambda *a, **k: fails.append(a))

        scheduler.run_batch(projects=["剧A"], mock=False)
        out = capsys.readouterr().out
        assert calls == [("会失败", 1, False), ("会成功", 1, False)]
        assert len(fails) == 1 and fails[0][0] == "剧A" and fails[0][1] == 1
        assert "炸了" in fails[0][2]
        assert "失败：" in out and "完成：ok.mp4" in out
        assert sends[-1][0] == "批处理完成"
        assert not (root / "剧A" / "pending.txt").exists()


class TestSecondsAndDaemon:
    def test_seconds_until_hms_future_and_next_day(self, monkeypatch):
        base = real_time.mktime((2027, 1, 2, 10, 0, 0, 0, 0, -1))
        now = [base]
        fake_time = types.SimpleNamespace(
            localtime=lambda *a: real_time.localtime(now[0]),
            mktime=real_time.mktime,
            time=lambda: now[0],
            sleep=lambda s: None,
            strftime=real_time.strftime,
        )
        monkeypatch.setattr(scheduler, "time", fake_time)
        assert scheduler.seconds_until_hms(12, 0) == pytest.approx(7200, abs=1)
        assert scheduler.seconds_until_hms(9, 0) == pytest.approx(82800, abs=1)
        # 正好等于目标时刻 → 也顺延到明天
        assert scheduler.seconds_until_hms(10, 0) == pytest.approx(86400, abs=1)

    def test_daemon_runs_and_survives_error(self, monkeypatch, capsys):
        monkeypatch.setattr(config, "BATCH_HOUR", 3)
        monkeypatch.setattr(config, "BATCH_MINUTE", 15)
        sleeps = []

        def fake_sleep(s):
            sleeps.append(s)
            if len(sleeps) >= 3:
                raise _Stop()

        monkeypatch.setattr(scheduler.time, "sleep", fake_sleep)
        monkeypatch.setattr(scheduler, "seconds_until_hms", lambda h, m: 5.0)
        calls = []
        sends = []

        def fake_batch(projects=None, mock=False):
            calls.append((projects, mock))
            if len(calls) == 1:
                raise RuntimeError("批处理炸了")

        monkeypatch.setattr(scheduler, "run_batch", fake_batch)
        monkeypatch.setattr(scheduler.notify, "send", lambda *a, **k: sends.append(a))
        with pytest.raises(_Stop):
            scheduler.daemon(projects=["A"], mock=True)
        out = capsys.readouterr().out
        assert "每天 03:15 执行一次" in out
        assert "Traceback (most recent call last)" in out
        assert "RuntimeError: 批处理炸了" in out
        # 循环里 sleep(max(10, 5)) 先睡再跑；异常后继续下一轮，直到第三次 sleep 抛 _Stop
        assert sleeps == [10, 10, 10]
        assert calls == [(["A"], True), (["A"], True)]
        assert len(sends) == 1 and sends[0][0] == "批处理异常"


class TestMain:
    def test_run_batch_with_cli_projects(self, monkeypatch):
        got = {}
        monkeypatch.setattr(scheduler, "run_batch", lambda projects=None, mock=False: got.update(projects=projects, mock=mock))
        assert scheduler.main(["--projects", "剧A, 剧B", "--mock"]) == 0
        assert got == {"projects": ["剧A", "剧B"], "mock": True}

    def test_projects_from_env(self, monkeypatch):
        got = {}
        monkeypatch.setattr(scheduler, "run_batch", lambda projects=None, mock=False: got.update(projects=projects, mock=mock))
        monkeypatch.setattr(scheduler.config, "env", lambda name, default="": "剧C,剧D")
        assert scheduler.main([]) == 0
        assert got == {"projects": ["剧C", "剧D"], "mock": False}

    def test_no_env_projects_is_none(self, monkeypatch):
        got = {}
        monkeypatch.setattr(scheduler, "run_batch", lambda projects=None, mock=False: got.update(projects=projects, mock=mock))
        monkeypatch.setattr(scheduler.config, "env", lambda name, default="": "")
        assert scheduler.main([]) == 0
        assert got["projects"] is None

    def test_daemon_flag(self, monkeypatch):
        got = {}

        def fake_daemon(projects=None, mock=False):
            got.update(projects=projects, mock=mock)

        monkeypatch.setattr(scheduler, "daemon", fake_daemon)
        assert scheduler.main(["--daemon", "--mock"]) == 0
        assert got == {"projects": None, "mock": True}
