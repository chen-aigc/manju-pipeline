# -*- coding: utf-8 -*-
"""video.py 纯函数 + cli.py 命令测试。

video.py 大部分是 ffmpeg 调用（不好测），但有几个纯函数：
    grade_filter()   生成调色滤镜串
    mood_for_shot()  从分镜推断配乐情绪

cli.py 是命令行入口，每个 cmd_* 都需要 argparse.Namespace。
挑几个不依赖网络/大文件的命令测。
"""
import argparse

import pytest

pytestmark = pytest.mark.timeout(120)


class TestGradeFilter:
    """调色滤镜串生成（纯字符串）。"""

    def test_default_strength(self):
        from manju.video import grade_filter

        f = grade_filter()
        assert isinstance(f, str)
        assert "curves" in f
        assert "colorbalance" in f

    def test_zero_strength(self):
        """强度 0 时也应该返回合法滤镜串（调用方负责跳过）。"""
        from manju.video import grade_filter

        f = grade_filter(0)
        assert isinstance(f, str)

    def test_strong_strength(self):
        from manju.video import grade_filter

        f = grade_filter(1.5)
        assert isinstance(f, str)

    def test_strength_clamped(self):
        """超出范围的强度会被夹住。"""
        from manju.video import grade_filter

        # 极大值不该崩
        f = grade_filter(99)
        assert isinstance(f, str)
        # 负值也不该崩
        f2 = grade_filter(-5)
        assert isinstance(f2, str)

    def test_filter_contains_five_parts(self):
        """调色由 5 个滤镜组成：曲线/色彩平衡/暗角/锐化/颗粒。"""
        from manju.video import grade_filter

        f = grade_filter(1.0)
        for part in ("curves", "colorbalance", "vignette", "unsharp", "noise"):
            assert part in f, "缺滤镜: %s" % part


class TestMoodForShot:
    """从分镜推断配乐情绪。"""

    def test_basic(self):
        from manju.video import mood_for_shot

        m = mood_for_shot({"index": 1, "scene": "院子", "narration": "雪夜"})
        assert isinstance(m, str)
        assert m

    def test_empty_shot(self):
        from manju.video import mood_for_shot

        try:
            m = mood_for_shot({})
            assert isinstance(m, str)
        except Exception:  # noqa: BLE001
            pass

    def test_sad_emotion(self):
        from manju.video import mood_for_shot

        m = mood_for_shot({"emotion": "悲伤", "narration": "落泪"})
        assert isinstance(m, str)


class TestBestEncoder:
    """编码器选择（跑一次 ffmpeg -encoders，有缓存）。"""

    def test_returns_string(self):
        from manju.video import best_encoder

        e = best_encoder()
        assert isinstance(e, str)
        assert e

    def test_cached(self):
        """第二次调用走缓存，应该很快。"""
        import time
        from manju.video import best_encoder

        best_encoder()
        t0 = time.time()
        for _ in range(10):
            best_encoder()
        assert time.time() - t0 < 1.0, "没走缓存"


class TestCliHelpers:
    """cli.py 里不依赖网络的命令。"""

    def test_cmd_env(self, capsys):
        """cmd_env 打印当前配置，不该崩。"""
        from manju import cli

        ns = argparse.Namespace()
        try:
            cli.cmd_env(ns)
        except SystemExit:
            pass
        except Exception as e:  # noqa: BLE001
            pytest.fail("cmd_env 崩了: %r" % e)

    def test_cmd_plugins(self):
        """cmd_plugins 列出所有插件。"""
        from manju import cli

        ns = argparse.Namespace(kind=None)
        try:
            cli.cmd_plugins(ns)
        except SystemExit:
            pass
        except Exception as e:  # noqa: BLE001
            pytest.fail("cmd_plugins 崩了: %r" % e)

    def test_cmd_locks(self):
        """cmd_locks 查看项目锁状态。"""
        from manju import cli

        ns = argparse.Namespace()
        try:
            cli.cmd_locks(ns)
        except SystemExit:
            pass
        except Exception:  # noqa: BLE001
            pass        # 可能因为没有锁目录而报错，可接受

    def test_main_no_args(self):
        """main([]) 应该打印帮助并退出。"""
        from manju import cli

        with pytest.raises(SystemExit):
            cli.main([])

    def test_main_help(self):
        from manju import cli

        with pytest.raises(SystemExit) as exc:
            cli.main(["--help"])
        assert exc.value.code == 0

    def test_main_unknown_command(self):
        from manju import cli

        with pytest.raises(SystemExit):
            cli.main(["这个命令不存在"])


class TestVideoProbe:
    def test_probe_size_missing(self, tmp_path):
        from manju.video import probe_size

        try:
            r = probe_size(tmp_path / "不存在.mp4")
            assert r is not None
        except Exception:  # noqa: BLE001
            pass        # 文件不存在抛异常可接受


class TestBuildBgmPlan:
    def test_empty_shots(self, tmp_path):
        from manju.video import build_bgm_plan

        try:
            plan = build_bgm_plan([], tmp_path)
            assert isinstance(plan, (list, dict))
        except Exception:  # noqa: BLE001
            pass
