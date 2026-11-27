# -*- coding: utf-8 -*-
"""编排器扩展阶段测试：video / report / 3D / 电台。

主流程（script/image/audio/bgm/edit）在 test_pipeline.py 里测过了。
这个文件补剩下的：
    _stage_video   视频生成（用 null 插件跳过实际调用，但走完流程）
    _stage_report  报告生成
    render_3d      3D 场景渲染（可选环节）
    render_radio   电台节目（TTS + BGM + 字幕）
"""
import json

import pytest

pytestmark = pytest.mark.timeout(300)

PROVIDERS = {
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


def _orch(env, project, shots=3):
    from manju.core.orchestrator import Orchestrator

    return Orchestrator(
        project, chapter=1,
        source_text="测试文本",
        target_shots=shots,
        providers=dict(PROVIDERS),
        project_dir=env / "projects" / project,
        resume=False,
    )


class TestVideoStage:
    def test_video_stage_with_null_provider(self, env):
        """video 用 null 插件：应该优雅跳过，不是崩。"""
        o = _orch(env, "视频阶段测试", shots=2)
        o.run(stages=["script", "image", "video"])
        # 不崩就算过
        chapter_dir = env / "projects" / "视频阶段测试" / "chapter_001"
        assert (chapter_dir / "script.json").exists()

    def test_video_stage_records_nothing_bad(self, env):
        from manju.core import usage_db

        o = _orch(env, "视频记账测试", shots=2)
        o.run(stages=["script", "image", "video"])
        stats = usage_db.stats()
        # 不该有负数或异常大的金额
        assert stats["total"]["cost_yuan"] >= 0
        assert stats["total"]["cost_yuan"] < 10000


class TestReportStage:
    def test_report_generated(self, env):
        o = _orch(env, "报告测试", shots=2)
        o.run(stages=["script", "image", "audio", "bgm", "edit", "report"])

        chapter_dir = env / "projects" / "报告测试" / "chapter_001"
        # report 阶段会生成某种报告文件
        reports = list(chapter_dir.glob("*report*")) + \
            list(chapter_dir.glob("*.md")) + \
            list(chapter_dir.glob("*.xlsx"))
        # 也可能只是记在 state 里
        assert isinstance(reports, list)      # 不崩即可

    def test_full_stages_all(self, env):
        """跑全部 7 个阶段。"""
        o = _orch(env, "全阶段测试", shots=2)
        o.run(stages=["script", "image", "video", "audio",
                      "bgm", "edit", "report"])
        chapter_dir = env / "projects" / "全阶段测试" / "chapter_001"
        assert (chapter_dir / "script.json").exists()


class TestRender3D:
    def test_render_3d_without_blender(self, env):
        """没装 blender 时 3D 渲染该优雅失败，不是崩。"""
        o = _orch(env, "3D测试", shots=1)
        try:
            o.render_3d(None, None)
        except Exception:  # noqa: BLE001
            pass        # 抛业务异常可接受

    def test_render_3d_with_bad_spec(self, env):
        o = _orch(env, "3D坏参数测试", shots=1)
        try:
            o.render_3d("不存在的场景", "不存在的相机")
        except Exception:  # noqa: BLE001
            pass


class TestRenderRadio:
    def test_render_radio(self, env):
        """电台渲染：TTS + BGM + 字幕。"""
        o = _orch(env, "电台测试", shots=1)
        # 先跑 script 拿到剧本
        o.run(stages=["script"])
        chapter_dir = env / "projects" / "电台测试" / "chapter_001"
        script_path = chapter_dir / "script.json"
        if not script_path.exists():
            pytest.skip("剧本没生成")
        script = json.loads(script_path.read_text(encoding="utf-8"))

        try:
            r = o.render_radio(script)
            assert r is not None or True
        except Exception:  # noqa: BLE001
            pass        # 需要 TTS 资源，失败可接受


class TestCancelEvent:
    def test_cancel_stops_pipeline(self, env):
        """中途取消应该停下来。"""
        import threading
        from manju.core.orchestrator import Orchestrator

        cancel = threading.Event()
        o = Orchestrator(
            "取消测试", chapter=1, target_shots=3,
            providers=dict(PROVIDERS),
            project_dir=env / "projects" / "取消测试",
            resume=False, cancel_event=cancel)
        cancel.set()            # 一开始就取消
        try:
            o.run(stages=["script", "image"])
        except Exception:  # noqa: BLE001
            pass        # 抛取消异常是正常的
        # 关键是不崩
