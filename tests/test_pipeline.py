# -*- coding: utf-8 -*-
"""端到端集成测试：用 mock 插件跑完整管线。

为什么这个测试最值：
    单个函数测试只能覆盖几十行，
    但跑一遍完整管线能同时覆盖：
        orchestrator.run()  → 各个 _stage_* 方法
        plugins 里 mock/placeholder/null/rhythm 的实现
        shots.shot_lines()  分镜解析
        state / ledger / usage_db 的写入
    一个测试下去几百行代码就覆盖了。

成本：¥0（全用 mock 系插件，不碰任何付费 API）。

注意 Orchestrator 的参数：
    project_dir 是**项目目录本身**（不是父目录），
    chapter_dir = project_dir / "chapter_001"。
    不传 project_dir 的话会走 config.PROJECTS_DIR / 项目名。
"""
import json
import time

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
def pipeline_env(tmp_path, monkeypatch):
    """造一个干净的项目环境（不动真实的 projects/）。"""
    from manju import config

    projects = tmp_path / "projects"
    projects.mkdir(parents=True, exist_ok=True)
    assets = tmp_path / "assets"
    (assets / "characters").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", assets)

    from manju.core import usage_db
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


def _make_orchestrator(env, project, shots=4, providers=None, resume=False):
    from manju.core.orchestrator import Orchestrator

    # 关键：project_dir 传项目目录本身
    return Orchestrator(
        project, chapter=1,
        source_text="一个落魄少年在雪夜被女主人收留，两人从戒备到信任",
        target_shots=shots,
        providers=dict(providers or PROVIDERS),
        project_dir=env / "projects" / project,
        resume=resume,
    )


def test_full_pipeline_mock(pipeline_env):
    """跑一次完整管线（mock 插件，零成本）。

    验证：剧本生成了、成片生成了、状态记录了、账本记了。
    """
    project = "集成测试项目"
    o = _make_orchestrator(pipeline_env, project, shots=4)
    result = o.run(stages=["script", "image", "audio", "bgm", "edit"])

    chapter_dir = pipeline_env / "projects" / project / "chapter_001"

    # 1. 剧本生成了
    script_file = chapter_dir / "script.json"
    assert script_file.exists(), "剧本没生成"
    script = json.loads(script_file.read_text(encoding="utf-8"))
    assert len(script.get("shots") or []) == 4, "镜数不对"

    # 2. 成片生成了
    out = chapter_dir / "chapter_001.mp4"
    assert out.exists(), "成片没生成"
    assert out.stat().st_size > 10000, "成片太小，多半是坏的"

    # 3. result 有视频
    assert result.video is not None

    # 4. 状态文件记录了
    state_file = chapter_dir / "state.json"
    assert state_file.exists()
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert state.get("items"), "状态文件是空的"

    # 5. 账本记了
    from manju.core import usage_db
    stats = usage_db.stats()
    assert stats["total"]["calls"] > 0, "没有任何记账"


def test_pipeline_resume_reuses_script(pipeline_env):
    """断点续跑：第二次跑不该重写已有的剧本。"""
    project = "续跑测试"

    o1 = _make_orchestrator(pipeline_env, project, shots=2)
    o1.run(stages=["script"])

    chapter_dir = pipeline_env / "projects" / project / "chapter_001"
    script_file = chapter_dir / "script.json"
    assert script_file.exists()

    mtime_before = script_file.stat().st_mtime
    time.sleep(1.1)                     # 确保 mtime 有区别

    o2 = _make_orchestrator(pipeline_env, project, shots=2, resume=True)
    o2.run(stages=["script"])

    assert script_file.stat().st_mtime == mtime_before, \
        "resume 没生效，剧本被重写了"


def test_pipeline_target_shots_respected(pipeline_env):
    """target_shots 要真的被遵守（mock 插件曾经硬卡 8 镜）。"""
    project = "镜数测试"
    o = _make_orchestrator(pipeline_env, project, shots=6)
    o.run(stages=["script"])

    script = json.loads(
        (pipeline_env / "projects" / project / "chapter_001"
         / "script.json").read_text(encoding="utf-8"))
    assert len(script["shots"]) == 6, "target_shots 没被遵守"


def test_pipeline_unknown_provider_recorded(pipeline_env):
    """指定不存在的插件：错误要被记下来（不是静默忽略）。

    注意编排器的设计：单个阶段失败**不往上抛** ——
    一个阶段挂了不该让整个任务崩，所以它把错误记进 result.errors 继续跑。
    这个测试验证的正是「错误被记下来了」。
    """
    project = "坏插件测试"
    o = _make_orchestrator(pipeline_env, project, shots=2,
                           providers={"script": "这个插件不存在"})
    result = o.run(stages=["script"])

    # 错误要有记录
    errors = getattr(result, "errors", []) or []
    joined = " ".join(str(e) for e in errors)
    assert "插件" in joined or "不存在" in joined, \
        "不存在的插件居然没被记成错误：%r" % errors


def test_pipeline_writes_usage_records(pipeline_env):
    """跑完之后 usage.db 里应该有多个阶段的记录。"""
    project = "记账测试"
    o = _make_orchestrator(pipeline_env, project, shots=3)
    o.run(stages=["script", "image", "audio"])

    from manju.core import usage_db
    stats = usage_db.stats()
    assert stats["total"]["calls"] >= 3, "阶段数比预期少"

    # by_stage 是列表（每项形如 {"stage": ..., "n": ..., "cost": ...}）
    by_stage = stats.get("by_stage") or []
    assert isinstance(by_stage, list)
    stages = set()
    for item in by_stage:
        if isinstance(item, dict):
            stages.add(item.get("stage") or "")
    assert "script" in stages or "image" in stages, \
        "没记录阶段信息：%r" % by_stage
