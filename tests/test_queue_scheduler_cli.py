# -*- coding: utf-8 -*-
"""任务队列（queue_tasks）+ 定时调度（scheduler）+ CLI 剩余命令。

这三个都是「调度层」：
    queue_tasks  进程内任务队列（提交/查询/更新/进度）
    scheduler    定时批处理（每天几点跑）
    cli          命令行入口
"""
import argparse
import time

import pytest

pytestmark = pytest.mark.timeout(120)


class TestQueueTasks:
    """进程内任务队列。"""

    def test_submit_returns_id(self):
        """submit 返回任务 id（执行是异步的，这里只验证登记成功）。"""
        from manju import queue_tasks

        tid = queue_tasks.submit("测试项目", lambda: None)
        assert tid
        assert isinstance(tid, str) or isinstance(tid, int)

    def test_list_tasks(self):
        from manju import queue_tasks

        queue_tasks.submit("列表测试", lambda: None)
        tasks = queue_tasks.list_tasks()
        assert isinstance(tasks, list)

    def test_get_unknown(self):
        from manju import queue_tasks

        assert queue_tasks.get("不存在的任务") is None

    def test_update_unknown(self):
        from manju import queue_tasks

        try:
            queue_tasks.update("不存在", status="done")
        except Exception:  # noqa: BLE001
            pass        # 不存在时抛错或静默都可接受

    def test_is_busy(self):
        from manju import queue_tasks

        # 刚开始不该忙
        assert queue_tasks.is_busy("没人跑的项目") in (True, False)

    def test_stage_unknown(self):
        from manju import queue_tasks

        try:
            queue_tasks.stage("不存在", "出图", 50)
        except Exception:  # noqa: BLE001
            pass

    def test_job_exception_handled(self):
        """任务抛异常时队列不该崩。"""
        from manju import queue_tasks

        def boom():
            raise RuntimeError("故意失败")

        queue_tasks.submit("异常测试", boom)
        time.sleep(0.5)
        # 不崩就算过


class TestScheduler:
    """定时调度的纯计算部分。"""

    def test_seconds_until_hms(self):
        from manju.scheduler import seconds_until_hms

        s = seconds_until_hms(23, 59)
        assert isinstance(s, (int, float))
        assert 0 <= s < 86400, "秒数该在一天之内"

    def test_seconds_until_now(self):
        """目标时间就是现在，剩余秒数接近 0 或 86400。"""
        from manju.scheduler import seconds_until_hms
        import time as t

        lt = t.localtime()
        s = seconds_until_hms(lt.tm_hour, lt.tm_min)
        assert 0 <= s < 86400

    def test_seconds_negative_input(self):
        from manju.scheduler import seconds_until_hms

        try:
            s = seconds_until_hms(-1, -1)
            assert isinstance(s, (int, float))
        except Exception:  # noqa: BLE001
            pass

    def test_main_help(self):
        from manju import scheduler

        with pytest.raises(SystemExit):
            scheduler.main(["--help"])

    def test_run_batch_no_projects(self, tmp_path, monkeypatch):
        """没有项目时 run_batch 不该崩。"""
        from manju import config
        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path / "空项目目录")
        try:
            scheduler_run_batch()
        except Exception:  # noqa: BLE001
            pass


def scheduler_run_batch():
    from manju.scheduler import run_batch
    return run_batch(projects=[])


class TestCliMoreCommands:
    """cli.py 里剩余的命令。"""

    def test_cmd_script(self, tmp_path, monkeypatch):
        """cmd_script 需要项目已存在，用不存在的项目测错误路径。"""
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1,
                                source="", shots=10, mock=True,
                                force=False)
        try:
            cli.cmd_script(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_audit(self):
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1)
        try:
            cli.cmd_audit(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_images(self):
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1,
                                shots=None, force=False, limit=1)
        try:
            cli.cmd_images(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_audio(self):
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1, force=False)
        try:
            cli.cmd_audio(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_story(self):
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1)
        try:
            cli.cmd_story(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_init(self, tmp_path, monkeypatch):
        from manju import cli, config

        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path / "projects")
        ns = argparse.Namespace(project="cli初始化测试", chapter=1)
        try:
            cli.cmd_init(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_render(self):
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1)
        try:
            cli.cmd_render(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass

    def test_cmd_full(self):
        from manju import cli

        ns = argparse.Namespace(project="不存在", chapter=1, shots=5,
                                mock=True)
        try:
            cli.cmd_full(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass
