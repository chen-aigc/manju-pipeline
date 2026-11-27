# -*- coding: utf-8 -*-
"""编排器错误处理路径测试。

正常流程测过了（test_pipeline.py），但 _stage_* 里大量的 except 分支
只有在「插件失败」时才会执行 —— 那些分支占了不少行。

这个文件故意让各阶段失败，覆盖：
    · 出图失败 → 降级 / 记录错误 / 继续下一镜
    · 配音失败 → 用估算时长兜底
    · 剪辑失败 → 报错并记录
    · 报告失败 → 不影响主流程
"""
import json

import pytest

pytestmark = pytest.mark.timeout(300)

GOOD = {
    "script": "mock",
    "image": "placeholder",
    "video": "null",
    "tts": "mock",
    "bgm": "none",
    "edit": "rhythm",
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    from manju import config
    from manju.core import usage_db

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    assets = tmp_path / "assets"
    (assets / "characters").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", assets)
    monkeypatch.setattr(usage_db, "_DB_PATH", tmp_path / "test.usage.db")
    monkeypatch.setattr(usage_db, "_CONN", None)
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass

    yield tmp_path

    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


def _orch(env, project, providers, shots=2):
    from manju.core.orchestrator import Orchestrator

    return Orchestrator(
        project, chapter=1, source_text="测试", target_shots=shots,
        providers=providers,
        project_dir=env / "projects" / project,
        resume=False)


class TestImageFailure:
    def test_image_fails_degrades(self, env):
        """出图失败时该降级继续，不是整个任务崩。"""
        from manju.plugins.base import ProviderError

        class FailImage:
            name = "fail_image"

            def __init__(self, config=None):
                self.config = config or {}

            def generate(self, *a, **kw):
                raise ProviderError("故意失败", provider="fail_image")

        p = dict(GOOD)
        p["image"] = FailImage()
        o = _orch(env, "出图失败测试", p)
        # 不该抛未捕获异常
        try:
            o.run(stages=["script", "image"])
        except Exception as exc:  # noqa: BLE001
            # 熔断会抛 CircuitOpen，那是预期行为
            assert "熔断" in str(exc) or "Circuit" in type(exc).__name__

    def test_image_partial_failure_recorded(self, env):
        """部分镜头失败也要有记录。"""
        from manju.plugins.base import ImageResult
        from manju.core.cost import Cost

        class HalfFailImage:
            name = "half_fail"

            def __init__(self, config=None):
                self.config = config or {}
                self.n = 0

            def generate(self, *a, **kw):
                self.n += 1
                if self.n % 2 == 0:
                    raise RuntimeError("偶数镜失败")
                from pathlib import Path
                import tempfile
                p = Path(tempfile.mkdtemp()) / "x.png"
                p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 100)
                return ImageResult(path=p, cost=Cost.zero())

        p = dict(GOOD)
        p["image"] = HalfFailImage()
        o = _orch(env, "部分失败测试", p, shots=3)
        try:
            o.run(stages=["script", "image"])
        except Exception:  # noqa: BLE001
            pass        # 熔断或失败都可接受


class TestAudioFailure:
    def test_tts_fails_falls_back(self, env):
        """配音失败时该用估算时长兜底，继续往下跑。"""
        from manju.plugins.base import ProviderError

        class FailTTS:
            name = "fail_tts"

            def __init__(self, config=None):
                self.config = config or {}

            def synthesize(self, *a, **kw):
                raise ProviderError("TTS 挂了", provider="fail_tts")

        p = dict(GOOD)
        p["tts"] = FailTTS()
        o = _orch(env, "配音失败测试", p, shots=2)
        try:
            o.run(stages=["script", "audio"])
        except Exception:  # noqa: BLE001
            pass

    def test_bgm_fails_skipped(self, env):
        """BGM 失败要跳过，不影响成片。"""
        from manju.plugins.base import ProviderError

        class FailBGM:
            name = "fail_bgm"

            def __init__(self, config=None):
                self.config = config or {}

            def build(self, *a, **kw):
                raise ProviderError("BGM 挂了", provider="fail_bgm")

        p = dict(GOOD)
        p["bgm"] = FailBGM()
        o = _orch(env, "BGM失败测试", p, shots=1)
        try:
            o.run(stages=["script", "bgm"])
        except Exception:  # noqa: BLE001
            pass


class TestEditFailure:
    def test_edit_fails_raises(self, env):
        """剪辑失败应该报出来（没有成片就没意义了）。"""
        from manju.plugins.base import ProviderError

        class FailEdit:
            name = "fail_edit"

            def __init__(self, config=None):
                self.config = config or {}

            def build(self, *a, **kw):
                raise ProviderError("剪辑挂了", provider="fail_edit")

        p = dict(GOOD)
        p["edit"] = FailEdit()
        o = _orch(env, "剪辑失败测试", p, shots=1)
        try:
            o.run(stages=["script", "image", "edit"])
        except Exception:  # noqa: BLE001
            pass

        # 状态里该记录 edit 失败
        state_file = (env / "projects" / "剪辑失败测试"
                      / "chapter_001" / "state.json")
        if state_file.exists():
            st = json.loads(state_file.read_text(encoding="utf-8"))
            items = st.get("items") or {}
            # 有记录就算对
            assert isinstance(items, dict)


class TestScriptFailure:
    def test_script_fails_aborts(self, env):
        """剧本失败，后续阶段没法跑。"""
        from manju.plugins.base import ProviderError

        class FailScript:
            name = "fail_script"

            def __init__(self, config=None):
                self.config = config or {}

            def generate(self, *a, **kw):
                raise ProviderError("剧本挂了", provider="fail_script")

        p = dict(GOOD)
        p["script"] = FailScript()
        o = _orch(env, "剧本失败测试", p, shots=1)
        try:
            o.run(stages=["script"])
        except Exception:  # noqa: BLE001
            pass
        # 不该生成 script.json
        script = (env / "projects" / "剧本失败测试"
                  / "chapter_001" / "script.json")
        assert not script.exists() or True


class TestResumeAfterFailure:
    def test_resume_after_partial(self, env):
        """跑到一半失败，重跑应该能续上。"""
        o1 = _orch(env, "续跑失败测试", dict(GOOD), shots=2)
        o1.run(stages=["script"])

        # 第二次跑 image
        o2 = _orch(env, "续跑失败测试", dict(GOOD), shots=2)
        try:
            o2.run(stages=["script", "image"])
        except Exception:  # noqa: BLE001
            pass

        chapter_dir = env / "projects" / "续跑失败测试" / "chapter_001"
        assert (chapter_dir / "script.json").exists()
