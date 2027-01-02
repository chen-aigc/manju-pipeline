# -*- coding: utf-8 -*-
"""插件调用监控（plugins/monitor.py）单元测试。

全部离线：限速器用假对象替换，日志走 capsys 捕获，不依赖真实插件与网络。
"""
import threading
import types
from decimal import Decimal
from pathlib import Path

import pytest

from manju import config
from manju.core import ratelimit
from manju.plugins import monitor


class _FakeLimiter:
    """记录 acquire/release，可选择在 acquire 时抛错。"""

    def __init__(self, acquire_exc=None, release_exc=None):
        self.acquire_exc = acquire_exc
        self.release_exc = release_exc
        self.acquired = []
        self.released = []

    def acquire(self, tag):
        self.acquired.append(tag)
        if self.acquire_exc:
            raise self.acquire_exc

    def release(self, tag):
        self.released.append(tag)
        if self.release_exc:
            raise self.release_exc


@pytest.fixture(autouse=True)
def fake_limiter(monkeypatch):
    lim = _FakeLimiter()
    monkeypatch.setattr(ratelimit, "limiter", lim)
    return lim


def _mode(monkeypatch, value):
    monkeypatch.setattr(config, "PLUGIN_TRACE", value)


class TestModeAndEnabled:
    @pytest.mark.parametrize("value,expected", [
        ("off", "off"), ("0", "0"), ("false", "false"), ("none", "none"),
        ("entry", "entry"), ("exit", "exit"), ("all", "all"), ("verbose", "verbose"),
    ])
    def test_mode_lowercases_and_defaults(self, monkeypatch, value, expected):
        _mode(monkeypatch, value.upper())
        assert monitor._mode() == expected

    def test_mode_default_when_empty(self, monkeypatch):
        _mode(monkeypatch, "")
        assert monitor._mode() == "exit"
        _mode(monkeypatch, None)
        assert monitor._mode() == "exit"

    @pytest.mark.parametrize("mode,entry,exit_", [
        ("off", False, False), ("0", False, False), ("false", False, False), ("none", False, False),
        ("entry", True, False), ("exit", False, True),
        ("all", True, True), ("both", True, True), ("verbose", True, True),
        ("weird", False, False),
    ])
    def test_enabled_matrix(self, monkeypatch, mode, entry, exit_):
        _mode(monkeypatch, mode)
        assert monitor._enabled("entry") is entry
        assert monitor._enabled("exit") is exit_

    def test_verbose_only_for_verbose_mode(self, monkeypatch):
        for mode, exp in (("verbose", True), ("all", False), ("exit", False), ("off", False)):
            _mode(monkeypatch, mode)
            assert monitor._verbose() is exp

    def test_cost_of_variants(self):
        class Cost:
            yuan = Decimal("0.1234")
            amount_si = 1234

        assert monitor._cost_of(types.SimpleNamespace(cost=Cost())) == pytest.approx(0.1234)
        assert monitor._cost_of(types.SimpleNamespace(cost=types.SimpleNamespace(amount_si=2500))) == pytest.approx(0.25)
        # 坏 yuan 回退到 amount_si；两个都坏返回 None
        bad = types.SimpleNamespace(yuan="abc", amount_si=100)
        assert monitor._cost_of(types.SimpleNamespace(cost=bad)) == pytest.approx(0.01)
        bad2 = types.SimpleNamespace(yuan="abc", amount_si="xyz")
        assert monitor._cost_of(types.SimpleNamespace(cost=bad2)) is None
        assert monitor._cost_of(types.SimpleNamespace(cost=None)) is None
        assert monitor._cost_of(object()) is None

    def test_elapsed_of_variants(self):
        assert monitor._elapsed_of(types.SimpleNamespace(elapsed="1.5")) == 1.5
        assert monitor._elapsed_of(types.SimpleNamespace(elapsed="bad")) is None
        assert monitor._elapsed_of(object()) is None

    def test_short_values(self):
        assert monitor._short("a" * 70, limit=10) == "a" * 10 + "…"
        assert monitor._short("a\nb", limit=10) == "a b"
        assert monitor._short((1080, 1920)) == "(1080,1920)"
        assert monitor._short([1, 2]) == "(1,2)"
        assert monitor._short([1, 2, 3]) == "[1, 2, 3]"
        assert monitor._short(Path("/x/y/shot.png")) == "shot.png"
        assert monitor._short(None) == "None"
        assert monitor._short(12.5) == "12.5"


class TestSigArgs:
    def test_bound_args_defaults_and_skips(self):
        def fn(self, prompt, size=(1, 2), keep_seed_on_retry=True, seed=None):
            pass

        import inspect
        sig = inspect.signature(fn)
        out = monitor._sig_args(sig, (object(),), {"prompt": "猫"})
        assert out == ["prompt=猫", "size=(1,2)", "seed=None"]

    def test_bind_failure_returns_empty(self):
        def fn(a, b):
            pass

        import inspect
        assert monitor._sig_args(inspect.signature(fn), (), {"a": 1}) == []


class TestCallContext:
    def test_push_pop_and_empty(self):
        while monitor._CallContext.pop() is not None:
            pass
        assert monitor._CallContext.current() is None
        assert monitor._CallContext.pop() is None
        a, b = {"n": "a"}, {"n": "b"}
        monitor._CallContext.push(a)
        monitor._CallContext.push(b)
        assert monitor._CallContext.current() is b
        assert monitor._CallContext.pop() is b
        assert monitor._CallContext.current() is a
        assert monitor._CallContext.pop() is a
        assert monitor._CallContext.current() is None

    def test_thread_isolation(self):
        while monitor._CallContext.pop() is not None:
            pass
        monitor._CallContext.push({"n": "main"})
        seen = {}
        started = threading.Event()
        release = threading.Event()

        def worker():
            seen["before"] = monitor._CallContext.current()
            monitor._CallContext.push({"n": "worker"})
            seen["during"] = monitor._CallContext.current()
            started.set()
            release.wait(timeout=5)
            monitor._CallContext.pop()
            seen["after"] = monitor._CallContext.current()

        t = threading.Thread(target=worker)
        t.start()
        assert started.wait(timeout=5)
        # 主线程栈不被子线程影响
        assert monitor._CallContext.current() == {"n": "main"}
        release.set()
        t.join(timeout=5)
        assert not t.is_alive()
        assert seen == {"before": None, "during": {"n": "worker"}, "after": None}
        monitor._CallContext.pop()


class TestMonitored:
    def test_exit_mode_logs_and_releases(self, monkeypatch, capsys, fake_limiter):
        _mode(monkeypatch, "exit")

        def fn(prompt, size=(64, 64)):
            return types.SimpleNamespace(cost=types.SimpleNamespace(yuan=Decimal("0.2")), seed=42, elapsed=0.001)

        wrapped = monitor.monitored("image", "fake", "generate")(fn)
        assert wrapped._monitored is True and wrapped._orig is fn
        assert wrapped.__name__ == "fn"
        res = wrapped("一只猫")
        assert res.seed == 42
        assert fake_limiter.acquired == ["image/fake"] and fake_limiter.released == ["image/fake"]
        out = capsys.readouterr().out
        lines = [ln for ln in out.splitlines() if ln.strip()]
        assert len(lines) == 1
        assert "[插件] image/fake" in lines[0] and "←" in lines[0]
        assert "¥0.2000" in lines[0] and "seed=42" in lines[0]
        # 内部耗时与外部耗时相差不大，不输出「内部」
        assert "内部" not in lines[0]
        # 调用结束栈为空
        assert monitor._CallContext.current() is None

    def test_entry_all_off_modes(self, monkeypatch, capsys):
        def fn(prompt, size=(1, 2)):
            return "ok"

        for mode, expect_entry, expect_exit in (("entry", True, False), ("all", True, True), ("off", False, False)):
            _mode(monkeypatch, mode)
            wrapped = monitor.monitored("image", "fake", "generate")(fn)
            capsys.readouterr()
            assert wrapped("猫", size=(3, 4)) == "ok"
            out = capsys.readouterr().out
            assert ("→" in out) is expect_entry, mode
            assert ("←" in out) is expect_exit, mode
            if expect_entry:
                assert "prompt=猫" in out and "size=(3,4)" in out

    def test_verbose_prints_result_and_traceback(self, monkeypatch, capsys):
        _mode(monkeypatch, "verbose")

        def ok(prompt):
            return "RESULT"

        assert monitor.monitored("image", "v", "generate")(ok)("x") == "RESULT"
        out = capsys.readouterr().out
        assert "返回: 'RESULT'" in out
        assert "→" in out and "←" in out

        def boom(prompt):
            raise ValueError("坏了")

        with pytest.raises(ValueError):
            monitor.monitored("image", "v", "generate")(boom)("x")
        cap2 = capsys.readouterr()
        out2, err2 = cap2.out, cap2.err
        assert "✗" in out2 and "ValueError: 坏了" in out2
        # traceback.print_exc() 走 stderr
        assert "Traceback (most recent call last)" in err2
        # 异常路径也要释放限速槽位并清栈
        assert monitor._CallContext.current() is None

    def test_error_logs_without_verbose(self, monkeypatch, capsys):
        _mode(monkeypatch, "exit")

        def boom(prompt):
            raise RuntimeError("失败原因")

        with pytest.raises(RuntimeError):
            monitor.monitored("video", "k", "generate")(boom)("提示词")
        out = capsys.readouterr().out
        assert "✗" in out and "RuntimeError: 失败原因" in out
        assert "Traceback" not in out

    def test_limit_rejection_and_timeout(self, monkeypatch, capsys):
        _mode(monkeypatch, "all")
        called = []

        def fn(prompt):
            called.append(prompt)
            return 1

        fake_limiter = _FakeLimiter(acquire_exc=RuntimeError("超出日配额"))
        monkeypatch.setattr(ratelimit, "limiter", fake_limiter)
        with pytest.raises(RuntimeError):
            monitor.monitored("image", "lim", "generate")(fn)("x")
        out = capsys.readouterr().out
        assert "限速拒绝: 超出日配额" in out
        assert called == [] and monitor._CallContext.current() is None

        monkeypatch.setattr(ratelimit, "limiter", _FakeLimiter(acquire_exc=TimeoutError("等待超时")))
        with pytest.raises(TimeoutError):
            monitor.monitored("image", "lim", "generate")(fn)("y")
        out2 = capsys.readouterr().out
        assert "限速超时: 等待超时" in out2
        assert called == []

    def test_release_exception_swallowed(self, monkeypatch, capsys):
        _mode(monkeypatch, "exit")
        monkeypatch.setattr(ratelimit, "limiter", _FakeLimiter(release_exc=RuntimeError("release boom")))

        def fn():
            return "ok"

        assert monitor.monitored("tts", "x", "synthesize")(fn)() == "ok"
        # 异常路径释放失败也不影响抛出的原异常
        def boom():
            raise ValueError("原错误")

        with pytest.raises(ValueError):
            monitor.monitored("tts", "x", "synthesize")(boom)()

    def test_elapsed_internal_marker_and_no_cost(self, monkeypatch, capsys):
        _mode(monkeypatch, "exit")

        def fn(prompt):
            # 内部耗时（5.0s）明显大于外部计时（0.1s）→ 输出「内部」标记
            return types.SimpleNamespace(elapsed=5.0)

        seq = iter([1000.0, 1000.1])
        monkeypatch.setattr(monitor.time, "time", lambda: next(seq))
        monitor.monitored("edit", "e", "build")(fn)("x")
        out = capsys.readouterr().out
        assert "←" in out and "内部5.0s" in out
        assert "¥" not in out and "seed=" not in out


class TestWrapClassAndAll:
    def test_wrap_class_wraps_main_methods_idempotently(self, capsys, monkeypatch):
        _mode(monkeypatch, "off")

        class FakeVideo:
            def generate(self, prompt):
                return "gen"

            def query(self, task_id):
                return "q"

            def helper(self):
                return "h"

        assert monitor.wrap_class(FakeVideo, "video", "fake") is FakeVideo
        assert getattr(FakeVideo.generate, "_monitored", False)
        assert getattr(FakeVideo.query, "_monitored", False)
        assert not getattr(FakeVideo.helper, "_monitored", False)
        first = FakeVideo.generate
        monitor.wrap_class(FakeVideo, "video", "fake")
        assert FakeVideo.generate is first       # 幂等，不重复包
        obj = FakeVideo()
        assert obj.generate("x") == "gen" and obj.query("t") == "q" and obj.helper() == "h"

    def test_wrap_class_unknown_kind_and_missing(self):
        class C:
            pass

        assert monitor.wrap_class(C, "unknown", "x") is C

        class D:
            def generate(self):
                return 1

        # kind=image 的主方法是 generate；缺失的方法跳过
        monitor.wrap_class(D, "tts", "x")
        assert not getattr(D.generate, "_monitored", False)

    def test_wrap_all_fake_registry(self, monkeypatch):
        _mode(monkeypatch, "off")
        state = {"wrapped": set()}
        monkeypatch.setattr(monitor, "_wrapped", state["wrapped"])

        class Img:
            def generate(self, prompt):
                return "img"

        class Bad:
            def generate(self):
                return "bad"

        providers = {"script": [], "image": ["ok"], "video": [], "tts": [], "bgm": [], "edit": [], "log": []}

        class Registry:
            def list_providers(self, kind):
                if kind == "video":
                    raise RuntimeError("坏插件")
                return providers.get(kind, [])

            def pick(self, kind, name):
                if name == "ok":
                    return Img()
                raise RuntimeError("pick 失败")

        reg = Registry()
        assert monitor.wrap_all(reg) == 1
        assert "image/ok" in state["wrapped"]
        assert getattr(Img.generate, "_monitored", False)
        # 第二次调用：已包装过 → 不重复计数
        assert monitor.wrap_all(reg) == 0

    def test_wrap_all_with_pick_failure(self, monkeypatch):
        _mode(monkeypatch, "off")
        monkeypatch.setattr(monitor, "_wrapped", set())

        class Registry:
            def list_providers(self, kind):
                return ["p"] if kind == "tts" else []

            def pick(self, kind, name):
                raise RuntimeError("坏了")

        assert monitor.wrap_all(Registry()) == 0

    def test_monitor_call(self, monkeypatch, capsys):
        _mode(monkeypatch, "exit")
        res = monitor.monitor_call("image", "m", "generate", lambda prompt: ("ok", prompt)[1], prompt="hi")
        assert res == "hi"
        out = capsys.readouterr().out
        assert "[插件] image/m" in out
        assert monitor._CallContext.current() is None
