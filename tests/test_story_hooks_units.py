# -*- coding: utf-8 -*-
"""离线单元测试：core.story_hooks（剧情连贯挂钩）。

覆盖：
    · 定妆照查找与检查器缓存
    · _visual_memory 的配置开关（VL_CHECK_ENABLED / VISUAL_CHECK_MODE / FACE_*）
    · enrich_prompt / record_and_check 的提示词与结果合并
    · prev_shot_image / scene_anchor_image 的取图规则
    · audit_episode 写报告与 summary

为什么大量使用假对象：视觉记忆依赖本地大模型，测试环境不该下载模型或联网；
ConsistencyChecker 与 StoryState 的真实实现分别由其他测试覆盖，这里只验证
挂钩本身的分支与参数传递。StoryState 使用真实实现（只写 tmp_path）。
"""
import json

import pytest

from manju import config
from manju.core import face_memory, story_hooks as sh, visual_memory


# ================================================================ 测试替身
class _FakeShotResult:
    def __init__(self, level):
        self.level = level

    def to_dict(self):
        return {"level": self.level, "shot_id": "shot_003"}


class _FakeChecker:
    """按预设等级返回结果；ref_fp=False 模拟"没有定妆照基准"。"""

    def __init__(self, levels=None, ref_fp=True):
        self.levels = list(levels or [])
        self.ref_fp = object() if ref_fp else None
        self.calls = []

    def check_shot(self, sid, img):
        self.calls.append((sid, img))
        return _FakeShotResult(self.levels.pop(0))


class _FakeStoryState:
    """只记录 record_and_check 会调用的三个方法。"""

    def __init__(self, prev="shot_001", conflicts=None):
        self.prev = prev
        self.conflicts = conflicts or []
        self.recorded = None
        self.conflict_calls = []

    def prev_shot(self, sid):
        return self.prev

    def check_conflicts(self, sid, state):
        self.conflict_calls.append((sid, state))
        return list(self.conflicts)

    def record_shot(self, sid, **kwargs):
        self.recorded = (sid, kwargs)


def _no_checkers(hooks):
    """让角色一致性检查全部跳过，集中验证视觉记忆/状态记录分支。"""
    fake = _FakeChecker(ref_fp=False)
    hooks._checker_for = lambda _name: fake
    return fake


def _no_vm(hooks):
    """关闭视觉记忆，避免 _visual_memory 去 import 本地模型。"""
    hooks._visual_memory = lambda: None
    return hooks


# ================================================================ 初始化与基准图
class TestInitAndPortrait:
    def test_paths_and_disabled_flag(self, tmp_path):
        ch = tmp_path / "chapter_001"
        hooks = sh.StoryHooks(ch, enabled=False)
        assert hooks.chapter_dir == ch
        assert hooks.chars_dir is None
        assert hooks.enabled is False
        assert hooks.state_path == ch / "story_state.json"
        assert hooks.rules_path == ch / "state_rules.json"
        assert hooks.report_path == ch / "consistency_report.json"
        assert hooks._checkers == {}

    def test_portrait_without_chars_dir(self, tmp_path):
        assert sh.StoryHooks(tmp_path / "ch")._portrait_for("林越") is None

    def test_portrait_chars_dir_missing(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch", tmp_path / "no_chars")
        assert hooks._portrait_for("林越") is None

    def test_portrait_prefers_png_then_jpg(self, tmp_path):
        chars = tmp_path / "chars"
        chars.mkdir()
        jpg = chars / "林越_2.jpg"
        png = chars / "林越_1.png"
        jpg.write_bytes(b"jpg")
        png.write_bytes(b"png")
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        # 候选顺序是 png 在前、jpg 在后，即使 jpg 文件名排序更靠前也选 png
        assert hooks._portrait_for("林越") == png

    def test_portrait_jpg_only(self, tmp_path):
        chars = tmp_path / "chars"
        chars.mkdir()
        jpg = chars / "月白_定妆.jpg"
        jpg.write_bytes(b"jpg")
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        assert hooks._portrait_for("月白") == jpg

    def test_portrait_subdirectory(self, tmp_path):
        chars = tmp_path / "chars"
        sub = chars / "月白"
        sub.mkdir(parents=True)
        first = sub / "a.png"
        second = sub / "b.png"
        first.write_bytes(b"a")
        second.write_bytes(b"b")
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        # 子目录里按文件名排序取第一张
        assert hooks._portrait_for("月白") == first

    def test_portrait_not_found(self, tmp_path):
        chars = tmp_path / "chars"
        chars.mkdir()
        (chars / "别人的图.png").write_bytes(b"x")
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        assert hooks._portrait_for("林越") is None


class TestCheckerFor:
    def test_checker_is_cached(self, tmp_path, monkeypatch):
        chars = tmp_path / "chars"
        chars.mkdir()
        portrait = chars / "林越_1.png"
        portrait.write_bytes(b"png")
        created = []

        class FakeConsistencyChecker:
            def __init__(self, ref):
                created.append(ref)
                self.ref_fp = object() if ref else None

        monkeypatch.setattr(sh, "ConsistencyChecker", FakeConsistencyChecker)
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        ck = hooks._checker_for("林越")
        ck2 = hooks._checker_for("林越")
        assert ck is ck2
        assert created == [portrait]
        assert ck.ref_fp is not None

        # 换一个角色会新建检查器，且没有定妆照时传 None
        created.clear()
        ck3 = hooks._checker_for("路人")
        assert created == [None]
        assert ck3.ref_fp is None


# ================================================================ 视觉记忆开关
class TestVisualMemory:
    def test_cached_value_returned_without_recompute(self, tmp_path, monkeypatch):
        hooks = sh.StoryHooks(tmp_path / "ch")
        sentinel = object()
        hooks._vm_visual = sentinel
        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        assert hooks._visual_memory() is sentinel

    def test_disabled_by_config(self, tmp_path, monkeypatch):
        hooks = sh.StoryHooks(tmp_path / "ch")
        monkeypatch.setattr(config, "VL_CHECK_ENABLED", False)
        assert hooks._visual_memory() is None
        assert hooks._vm_visual is None

    def test_mode_off(self, tmp_path, monkeypatch):
        hooks = sh.StoryHooks(tmp_path / "ch", tmp_path / "chars")
        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", "OFF")
        assert hooks._visual_memory() is None

    def test_no_chars_dir_returns_none(self, tmp_path, monkeypatch):
        hooks = sh.StoryHooks(tmp_path / "ch")
        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", "face")
        assert hooks._visual_memory() is None

    def test_face_mode_forced_even_when_auto_flag_off(self, tmp_path, monkeypatch):
        chars = tmp_path / "chars"
        chars.mkdir()
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        created = []

        class FaceIdentityMemory:
            def __init__(self, chars_dir):
                created.append(chars_dir)

        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", "face")
        monkeypatch.setattr(config, "FACE_CHECK_ENABLED", False)
        monkeypatch.setattr(face_memory, "available", lambda: True)
        monkeypatch.setattr(face_memory, "FaceIdentityMemory", FaceIdentityMemory)
        vm = hooks._visual_memory()
        assert isinstance(vm, FaceIdentityMemory)
        assert created == [chars]

    @pytest.mark.parametrize("mode,face_flag", [
        ("auto", True),      # auto 按 FACE_CHECK_ENABLED 决定
        ("face", False),     # face 强制走人脸，忽略 auto 开关
    ])
    def test_face_branch_selection(self, tmp_path, monkeypatch, mode, face_flag):
        chars = tmp_path / "chars"
        chars.mkdir()
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        created = []

        class FaceIdentityMemory:
            def __init__(self, chars_dir):
                created.append(chars_dir)

        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", mode)
        monkeypatch.setattr(config, "FACE_CHECK_ENABLED", face_flag)
        monkeypatch.setattr(face_memory, "available", lambda: True)
        monkeypatch.setattr(face_memory, "FaceIdentityMemory", FaceIdentityMemory)
        assert isinstance(hooks._visual_memory(), FaceIdentityMemory)
        assert created == [chars]

    def test_face_unavailable_returns_none(self, tmp_path, monkeypatch):
        chars = tmp_path / "chars"
        chars.mkdir()
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", "face")
        monkeypatch.setattr(face_memory, "available", lambda: False)
        assert hooks._visual_memory() is None

    @pytest.mark.parametrize("mode,face_flag", [
        ("clip", True),      # clip 强制走 CLIP，即使人脸开关为真
        ("auto", False),     # auto 且人脸开关关闭 → CLIP
    ])
    def test_clip_branch_selection(self, tmp_path, monkeypatch, mode, face_flag):
        chars = tmp_path / "chars"
        chars.mkdir()
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        created = []

        class CharacterVisualMemory:
            def __init__(self, chars_dir):
                created.append(chars_dir)

        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", mode)
        monkeypatch.setattr(config, "FACE_CHECK_ENABLED", face_flag)
        monkeypatch.setattr(visual_memory, "available", lambda: True)
        monkeypatch.setattr(visual_memory, "CharacterVisualMemory", CharacterVisualMemory)
        assert isinstance(hooks._visual_memory(), CharacterVisualMemory)
        assert created == [chars]

    def test_clip_unavailable_returns_none(self, tmp_path, monkeypatch):
        chars = tmp_path / "chars"
        chars.mkdir()
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", "clip")
        monkeypatch.setattr(visual_memory, "available", lambda: False)
        assert hooks._visual_memory() is None

    def test_constructor_error_is_swallowed_and_cached(self, tmp_path, monkeypatch, capsys):
        chars = tmp_path / "chars"
        chars.mkdir()
        hooks = sh.StoryHooks(tmp_path / "ch", chars)
        attempts = []

        class FaceIdentityMemory:
            def __init__(self, chars_dir):
                attempts.append(chars_dir)
                raise RuntimeError("模型加载失败")

        monkeypatch.setattr(config, "VL_CHECK_ENABLED", True)
        monkeypatch.setattr(config, "VISUAL_CHECK_MODE", "face")
        monkeypatch.setattr(face_memory, "available", lambda: True)
        monkeypatch.setattr(face_memory, "FaceIdentityMemory", FaceIdentityMemory)
        assert hooks._visual_memory() is None
        assert "不可用（退回像素指纹）" in capsys.readouterr().out
        # 失败结果也缓存，避免每次生成都重试加载模型
        assert hooks._visual_memory() is None
        assert len(attempts) == 1


# ================================================================ 生成前：提示词
class TestEnrichPrompt:
    def test_disabled_returns_original(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch", enabled=False)
        assert hooks.enrich_prompt({"id": "shot_002"}, "基础提示词") == ("基础提示词", [])

    def test_build_prompt_called_with_parsed_chars(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch")
        calls = []

        def fake_build(sid, chars, extra_events=None):
            calls.append((sid, chars, extra_events))
            return "林越 保持 clothing：青衣", ["warn1"]

        hooks.state.build_prompt = fake_build
        shot = {"index": 3, "characters": " 林越, 月白 ,, "}
        prompt, warns = hooks.enrich_prompt(shot, "基础", extra_events=["包扎"])
        assert calls == [("shot_003", ["林越", "月白"], ["包扎"])]
        assert prompt == "基础\n\n【延续上一镜的状态】林越 保持 clothing：青衣"
        assert warns == ["warn1"]

    def test_explicit_shot_id_wins(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch")
        seen = []
        hooks.state.build_prompt = lambda sid, chars, extra_events=None: (
            seen.append((sid, chars)) or ("addon", []))
        shot = {"id": "shot_009", "index": 1, "characters": ["林越"]}
        prompt, _ = hooks.enrich_prompt(shot, "基础")
        assert seen == [("shot_009", ["林越"])]
        assert prompt.endswith("【延续上一镜的状态】addon")

    @pytest.mark.parametrize("characters", [None, [], " , "])
    def test_empty_characters(self, tmp_path, characters):
        hooks = sh.StoryHooks(tmp_path / "ch")
        seen = []
        hooks.state.build_prompt = lambda sid, chars, extra_events=None: (
            seen.append(chars) or ("", []))
        shot = {"index": 1, "characters": characters}
        prompt, warns = hooks.enrich_prompt(shot, "基础")
        assert seen == [[]]
        assert prompt == "基础" and warns == []

    def test_no_addon_keeps_base_prompt(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch")
        hooks.state.build_prompt = lambda sid, chars, extra_events=None: ("", ["w"])
        prompt, warns = hooks.enrich_prompt({"index": 2, "characters": []}, "基础")
        assert prompt == "基础"
        assert warns == ["w"]

    def test_real_state_round_trip(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "chapter_001")
        hooks.state.record_shot(
            "shot_001", {"林越": {"clothing": "青衣", "wounds": ["刀伤"]}},
            scene="院门外", light="冷蓝夜色", events=[])
        prompt, warns = hooks.enrich_prompt(
            {"id": "shot_002", "characters": ["林越", "路人"]}, "基础")
        assert "【延续上一镜的状态】" in prompt
        assert "林越 保持 clothing：青衣" in prompt
        assert "林越 保持 wounds：刀伤" in prompt
        assert "光线保持：冷蓝夜色" in prompt
        assert warns == ["角色 路人 在上一镜没有记录，无法传递状态"]
        # 当前镜还没记录，因此上一镜仍是 shot_001
        assert hooks.state.prev_shot("shot_002") == "shot_001"


# ================================================================ 生成后：记录与检查
class TestRecordAndCheck:
    def test_disabled_returns_empty_result(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch", enabled=False)
        res = hooks.record_and_check({"id": "shot_002"}, "img.png")
        assert res == {"consistency": [], "recorded": False, "level": "OK"}

    @pytest.mark.parametrize("levels,worst", [
        (["OK", "OK"], "OK"),
        (["WARN", "OK"], "WARN"),
        (["WARN", "FAIL"], "FAIL"),
        (["FAIL", "WARN"], "FAIL"),
    ])
    def test_consistency_worst_level(self, tmp_path, levels, worst):
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch"))
        ck_a = _FakeChecker([levels[0]])
        ck_b = _FakeChecker([levels[1]])
        hooks._checker_for = lambda name: {"林越": ck_a, "月白": ck_b}[name]
        shot = {"id": "shot_003", "characters": "林越,月白"}
        res = hooks.record_and_check(shot, "img.png")
        assert res["level"] == worst
        assert res["recorded"] is False
        assert len(res["consistency"]) == 2
        assert ck_a.calls == [("shot_003", "img.png")]
        assert ck_b.calls == [("shot_003", "img.png")]

    def test_checker_without_reference_is_skipped(self, tmp_path):
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch"))
        fake = _FakeChecker(ref_fp=False)
        hooks._checker_for = lambda _name: fake
        res = hooks.record_and_check({"id": "shot_003", "characters": ["林越"]}, "img.png")
        assert res["consistency"] == [] and res["level"] == "OK"
        assert fake.calls == []

    def test_visual_memory_clip_items_and_thresholds(self, tmp_path, monkeypatch):
        chars = tmp_path / "chars"
        chars.mkdir()
        portrait = chars / "林越_1.png"
        portrait.write_bytes(b"png")
        second = chars / "月白_1.png"
        second.write_bytes(b"png")
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch", chars))
        _no_checkers(hooks)

        class _ClipVM:
            def __init__(self):
                self.kwargs = None
                self.expects = None

            def check(self, img, expects, warn, fail):
                self.kwargs = {"warn": warn, "fail": fail}
                self.expects = dict(expects)
                # 非 tuple 返回值：detected 视为未知
                return [
                    {"level": "OK", "character": "林越", "sim": 0.95},
                    {"level": "WARN", "character": "月白", "sim": 0.70},
                    {"level": "FAIL", "character": "林越", "sim": 0.40},
                ]

        vm = _ClipVM()
        hooks._visual_memory = lambda: vm
        monkeypatch.setattr(config, "VL_SIM_WARN", 0.8)
        monkeypatch.setattr(config, "VL_SIM_FAIL", 0.6)
        res = hooks.record_and_check(
            {"id": "shot_003", "characters": ["林越", "月白", "无照"]}, "img.png")
        assert vm.kwargs == {"warn": 0.8, "fail": 0.6}
        # 只把有定妆照的角色交给视觉记忆
        assert vm.expects == {"林越": portrait, "月白": second}
        notes = [c for c in res["consistency"] if "character" in c]
        assert [c["character"] for c in notes] == ["月白", "林越"]
        assert notes[0]["level"] == "WARN" and notes[0]["sim"] == 0.70
        assert notes[1]["level"] == "FAIL" and notes[1]["sim"] == 0.40
        assert "视觉不符：月白 和定妆照相似度 0.700" in notes[0]["notes"][0]
        assert res["level"] == "FAIL"
        # 只有 WARN/FAIL 上报，OK 不刷屏
        assert all(c["level"] != "OK" for c in notes)

    def test_face_memory_no_face_adds_info(self, tmp_path, monkeypatch):
        chars = tmp_path / "chars"
        chars.mkdir()
        portrait = chars / "林越_1.png"
        portrait.write_bytes(b"png")
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch", chars))
        _no_checkers(hooks)

        class FaceIdentityMemory:
            def __init__(self):
                self.kwargs = None
                self.expects = None

            def check(self, img, expects, warn, fail):
                self.kwargs = {"warn": warn, "fail": fail}
                self.expects = dict(expects)
                return [], 0        # 检不出人脸

        vm = FaceIdentityMemory()
        hooks._visual_memory = lambda: vm
        monkeypatch.setattr(config, "FACE_SIM_WARN", 0.5)
        monkeypatch.setattr(config, "FACE_SIM_FAIL", 0.3)
        res = hooks.record_and_check(
            {"id": "shot_003", "characters": ["林越"]}, "img.png")
        assert vm.kwargs == {"warn": 0.5, "fail": 0.3}
        assert vm.expects == {"林越": portrait}
        assert len(res["consistency"]) == 1
        info = res["consistency"][0]
        assert info["level"] == "INFO" and info["shot_id"] == "shot_003"
        assert "人脸检不出" in info["notes"][0]
        # INFO 不算失败，也不升级 worst
        assert res["level"] == "OK"

    def test_face_memory_detected_and_warn_updates_level(self, tmp_path, monkeypatch):
        chars = tmp_path / "chars"
        chars.mkdir()
        (chars / "林越_1.png").write_bytes(b"png")
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch", chars))
        _no_checkers(hooks)

        class FaceIdentityMemory:
            def check(self, img, expects, warn, fail):
                return [{"level": "WARN", "character": "林越", "sim": 0.49}], 2

        hooks._visual_memory = lambda: FaceIdentityMemory()
        res = hooks.record_and_check(
            {"id": "shot_003", "characters": ["林越"]}, "img.png")
        # detected=2 不产生 INFO 记录，只有 WARN 一条
        assert len(res["consistency"]) == 1
        assert res["consistency"][0]["level"] == "WARN"
        assert res["level"] == "WARN"

    def test_visual_memory_error_does_not_break_result(self, tmp_path, capsys):
        chars = tmp_path / "chars"
        chars.mkdir()
        (chars / "林越_1.png").write_bytes(b"png")
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch", chars))
        _no_checkers(hooks)

        class _BrokenVM:
            def check(self, img, expects, warn, fail):
                raise RuntimeError("向量库炸了")

        hooks._visual_memory = lambda: _BrokenVM()
        res = hooks.record_and_check(
            {"id": "shot_003", "characters": ["林越"]}, "img.png")
        assert res["consistency"] == [] and res["level"] == "OK"
        assert "校验失败（继续）" in capsys.readouterr().out

    def test_visual_memory_not_called_without_characters(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch")
        calls = []

        class _VM:
            def check(self, *args, **kwargs):
                calls.append(1)
                return []

        hooks._visual_memory = lambda: _VM()
        res = hooks.record_and_check({"id": "shot_003", "characters": []}, "img.png")
        assert calls == [] and res["level"] == "OK"

    def test_state_recorded_with_events_override(self, tmp_path):
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch"))
        fake_state = _FakeStoryState(prev="shot_001", conflicts=[{
            "character": "林越", "field": "wounds",
            "prev": ["刀伤"], "new": [], "reason": "伤痕必须持续",
        }])
        hooks.state = fake_state
        hooks._checker_for = lambda _name: _FakeChecker(["OK"])
        state = {
            "characters": {"林越": {"wounds": [], "clothing": "白衣"}},
            "scene": "院门外", "light": "晨光", "location": "村口",
            "time_of_day": "day", "events": ["自动事件"],
        }
        res = hooks.record_and_check(
            {"id": "shot_003", "characters": ["林越"]}, "img.png",
            state=state, events=["包扎"])
        assert res["recorded"] is True
        assert res["level"] == "WARN"
        # 第一条是角色一致性检查的 OK；冲突是追加进来的 WARN
        conflict = next(c for c in res["consistency"] if c["level"] == "WARN")
        assert conflict["shot_id"] == "shot_003"
        assert "剧情冲突：林越 的 wounds 从 ['刀伤'] 变为 []" in conflict["notes"][0]
        assert "伤痕必须持续" in conflict["notes"][0]
        assert fake_state.conflict_calls == [("shot_003", state)]
        sid, kwargs = fake_state.recorded
        assert sid == "shot_003"
        assert kwargs["characters"] == state["characters"]
        assert kwargs["scene"] == "院门外" and kwargs["light"] == "晨光"
        assert kwargs["location"] == "村口" and kwargs["time_of_day"] == "day"
        assert kwargs["events"] == ["包扎"]
        assert kwargs["image"] == "img.png"

    def test_state_events_fallback_to_state_field(self, tmp_path):
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch"))
        fake_state = _FakeStoryState(prev=None)
        hooks.state = fake_state
        hooks._checker_for = lambda _name: _FakeChecker(["OK"])
        state = {"characters": {"林越": {}}, "events": ["自动事件"]}
        res = hooks.record_and_check(
            {"id": "shot_001", "characters": ["林越"]}, "img.png", state=state)
        assert res["recorded"] is True and res["level"] == "OK"
        assert fake_state.conflict_calls == []          # 第一镜没有上一镜可冲突
        assert fake_state.recorded[1]["events"] == ["自动事件"]
        assert fake_state.recorded[1]["image"] == "img.png"

    def test_conflict_warn_does_not_downgrade_fail(self, tmp_path):
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch"))
        fake_state = _FakeStoryState(prev="shot_001", conflicts=[{
            "character": "林越", "field": "clothing",
            "prev": "青衣", "new": "白衣", "reason": "服装不变",
        }])
        hooks.state = fake_state
        hooks._checker_for = lambda _name: _FakeChecker(["FAIL"])
        res = hooks.record_and_check(
            {"id": "shot_003", "characters": ["林越"]}, "img.png",
            state={"characters": {"林越": {"clothing": "白衣"}}})
        levels = [c["level"] for c in res["consistency"]]
        assert "FAIL" in levels and "WARN" in levels
        assert res["level"] == "FAIL"

    def test_state_none_means_not_recorded(self, tmp_path):
        hooks = _no_vm(sh.StoryHooks(tmp_path / "ch"))
        fake_state = _FakeStoryState()
        hooks.state = fake_state
        hooks._checker_for = lambda _name: _FakeChecker(["OK"])
        res = hooks.record_and_check(
            {"id": "shot_003", "characters": ["林越"]}, "img.png", state=None)
        assert res["recorded"] is False
        assert fake_state.recorded is None
        assert fake_state.conflict_calls == []

    def test_real_state_integration_conflict(self, tmp_path):
        hooks = _no_vm(sh.StoryHooks(tmp_path / "chapter_001"))
        # 第一镜记录受伤；第二镜没有"治疗"事件却把伤清了 → 应报冲突
        first = {"characters": {"林越": {"wounds": ["刀伤"], "clothing": "青衣"}}}
        hooks.record_and_check({"id": "shot_001", "characters": []}, "img.png", state=first)
        second = {"characters": {"林越": {"wounds": [], "clothing": "青衣"}}}
        res = hooks.record_and_check(
            {"id": "shot_002", "characters": []}, "img.png", state=second)
        assert res["recorded"] is True and res["level"] == "WARN"
        assert any("伤痕必须持续" in c["notes"][0] for c in res["consistency"])
        assert hooks.state_path.exists()

        # 第三镜带"治疗"事件，伤痕清空是允许的
        third = {"characters": {"林越": {"wounds": [], "clothing": "青衣"}},
                 "events": ["治疗"]}
        res2 = hooks.record_and_check(
            {"id": "shot_003", "characters": []}, "img.png", state=third)
        assert res2["level"] == "OK"
        # 真实记录也保留了图片路径，供下一镜做画面延续
        assert hooks.state.get_shot("shot_002")["image"] == "img.png"


# ================================================================ 上一镜画面
class TestPrevShotImage:
    def test_returns_previous_recorded_image(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch")
        img = tmp_path / "shot_001.png"
        img.write_bytes(b"x")
        hooks.state.record_shot("shot_001", {}, image=str(img))
        assert hooks.prev_shot_image({"id": "shot_002"}) == img
        # 没有指定 id 时按 index 拼出 shot_002，上一镜仍是 shot_001
        assert hooks.prev_shot_image({"index": 2}) == img
        # 第一镜没有上一镜
        assert hooks.prev_shot_image({"id": "shot_001"}) is None

    def test_missing_prev_image_returns_none(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch")
        assert hooks.prev_shot_image({"id": "shot_002"}) is None   # 没有任何记录
        hooks.state.record_shot("shot_001", {})                    # 有记录但没图
        assert hooks.prev_shot_image({"id": "shot_002"}) is None
        hooks.state.record_shot("shot_002", {}, image=str(tmp_path / "ghost.png"))
        # 记录里的图片文件已不存在
        assert hooks.prev_shot_image({"id": "shot_003"}) is None

    def test_disabled_returns_none(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "ch", enabled=False)
        img = tmp_path / "shot_001.png"
        img.write_bytes(b"x")
        hooks.state.record_shot("shot_001", {}, image=str(img))
        assert hooks.prev_shot_image({"id": "shot_002"}) is None


# ================================================================ 场景锚点
def _anchor_hooks(tmp_path, enabled=True):
    """构造同场景/跨场景的已生成镜头记录；图片文件都是真实存在的空文件。"""
    hooks = sh.StoryHooks(tmp_path / "chapter_001", enabled=enabled)
    images = {}
    for i in (1, 2, 3, 4):
        p = tmp_path / f"i{i}.png"
        p.write_bytes(b"x")
        images[i] = p
    hooks.state.data["shots"] = {
        "shot_001": {"scene": "破屋", "image": str(images[1])},
        "shot_002": {"scene": "院外", "image": str(images[2])},
        "shot_003": {"scene": " 破屋 ", "image": str(images[3])},
        "shot_004": {"scene": "破屋", "image": str(images[4])},
        "bad_id": {"scene": "破屋", "image": str(images[1])},
    }
    return hooks, images


class TestSceneAnchor:
    def test_picks_earliest_same_scene_image(self, tmp_path):
        hooks, images = _anchor_hooks(tmp_path)
        shot = {"id": "shot_004", "index": 4, "scene": "破屋"}
        # 同场景候选：shot_001、shot_003；bad_id 编号无法解析应跳过
        assert hooks.scene_anchor_image(shot) == images[1]

    def test_scene_match_strips_whitespace(self, tmp_path):
        hooks, images = _anchor_hooks(tmp_path)
        # 删掉最早的 shot_001，剩下的同场景只有带空格的 shot_003
        del hooks.state.data["shots"]["shot_001"]
        shot = {"id": "shot_004", "index": 4, "scene": "破屋"}
        assert hooks.scene_anchor_image(shot) == images[3]

    def test_current_first_shot_has_no_earlier_anchor(self, tmp_path):
        hooks, _ = _anchor_hooks(tmp_path)
        shot = {"id": "shot_001", "index": 1, "scene": "破屋"}
        # 同场景的 shot_003/shot_004 都在后面，不能拿来剧透构图
        assert hooks.scene_anchor_image(shot) is None

    def test_later_shots_are_excluded(self, tmp_path):
        hooks, images = _anchor_hooks(tmp_path)
        shot = {"id": "shot_003", "index": 3, "scene": "破屋"}
        # 早于 3 的同场景只有 shot_001；shot_004 在后面被排除
        assert hooks.scene_anchor_image(shot) == images[1]

    def test_index_zero_disables_order_filter(self, tmp_path):
        hooks, images = _anchor_hooks(tmp_path)
        shot = {"id": "shot_003", "index": 0, "scene": "破屋"}
        # index=0 视为未知编号，不按先后过滤；仍取编号最早的同场景图
        assert hooks.scene_anchor_image(shot) == images[1]

    @pytest.mark.parametrize("shot", [
        {"id": "shot_004", "index": 4},                 # 没有 scene
        {"id": "shot_004", "index": 4, "scene": "  "},  # 空白 scene
    ])
    def test_without_scene_returns_none(self, tmp_path, shot):
        hooks, _ = _anchor_hooks(tmp_path)
        assert hooks.scene_anchor_image(shot) is None

    def test_missing_or_empty_image_records_are_skipped(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "chapter_001")
        hooks.state.data["shots"] = {
            "shot_001": {"scene": "破屋", "image": str(tmp_path / "ghost.png")},
            "shot_002": {"scene": "破屋"},
        }
        assert hooks.scene_anchor_image({"id": "shot_003", "index": 3, "scene": "破屋"}) is None
        assert hooks.scene_anchor_image({"id": "shot_001", "index": 1, "scene": "破屋"}) is None

    def test_no_records_returns_none(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "chapter_001")
        assert hooks.scene_anchor_image({"id": "shot_002", "index": 2, "scene": "破屋"}) is None

    def test_disabled_returns_none(self, tmp_path):
        hooks, _images = _anchor_hooks(tmp_path, enabled=False)
        assert hooks.scene_anchor_image(
            {"id": "shot_004", "index": 4, "scene": "破屋"}) is None

    def test_script_parameter_is_optional_and_unused(self, tmp_path):
        hooks, images = _anchor_hooks(tmp_path)
        shot = {"id": "shot_004", "index": 4, "scene": "破屋"}
        # 传不传 script 都按 story_state 里的已生成记录取图
        assert hooks.scene_anchor_image(shot, script={"shots": []}) == images[1]


# ================================================================ 整批审核与摘要
class TestAuditAndSummary:
    def test_audit_episode_writes_report(self, tmp_path, monkeypatch):
        # chapter_dir 故意不存在，验证 audit_episode 会自己创建父目录
        hooks = sh.StoryHooks(tmp_path / "deep" / "chapter_001")
        seen = {}

        class _Report:
            def to_dict(self):
                return {"stats": {"OK": 1}, "shots": [{"shot_id": "s1"}]}

        class _Checker:
            def __init__(self, ref):
                seen["ref"] = ref

            def audit_batch(self, shots):
                seen["shots"] = shots
                return _Report()

        monkeypatch.setattr(sh, "ConsistencyChecker", _Checker)
        shots = [{"id": "s1", "path": "a.png"}]
        report = hooks.audit_episode(shots)
        assert isinstance(report, _Report)
        assert seen == {"ref": None, "shots": shots}
        data = json.loads(hooks.report_path.read_text(encoding="utf-8"))
        assert data == {"stats": {"OK": 1}, "shots": [{"shot_id": "s1"}]}

    def test_audit_episode_can_skip_report(self, tmp_path, monkeypatch):
        hooks = sh.StoryHooks(tmp_path / "chapter_001")

        class _Report:
            def to_dict(self):
                return {"stats": {}, "shots": []}

        class _Checker:
            def __init__(self, ref):
                self.ref = ref

            def audit_batch(self, shots):
                return _Report()

        monkeypatch.setattr(sh, "ConsistencyChecker", _Checker)
        report = hooks.audit_episode([], write_report=False)
        assert isinstance(report, _Report)
        assert not hooks.report_path.exists()

    def test_summary_from_real_state(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "chapter_001")
        hooks.state.record_shot(
            "shot_002", {"林越": {"clothing": "白衣", "wounds": ["刀伤"]}}, scene="院门外")
        hooks.state.record_shot("shot_001", {"月白": {"clothing": "青衫"}}, scene="门外")
        text = hooks.summary()
        lines = text.splitlines()
        assert lines[0] == "shot_001 | 门外 | 月白(青衫)"
        assert lines[1] == "shot_002 | 院门外 | 林越(白衣,伤:刀伤)"

    def test_summary_empty(self, tmp_path):
        hooks = sh.StoryHooks(tmp_path / "chapter_001")
        assert hooks.summary() == ""
