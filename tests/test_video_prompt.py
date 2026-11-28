# -*- coding: utf-8 -*-
"""视频提示词拼装 + 时长计算 的回归测试。

这块是 2026-11-28 补的，改动前的问题是：
    编排层给视频模型传的是 shot["image_prompt_en"]（一句静态画面描述），
    action_en / env_motion / camera / emotion_en 四个字段全被丢掉，
    而引擎时长还被 min(5.0) 硬锁死 —— 引擎支持 15/30 秒却完全用不上。

所以这里的测试盯三件事：
    1. 拼出来的提示词确实用上了那些字段，且**只有英文**（中文会让模型跑偏）
    2. 时长计算能被配置和剧本控制，不再被写死
    3. 开关 VIDEO_PROMPT=off 能退回旧行为（应急 / 对比实验）
"""
import pytest

from manju.core import video_prompt as vp
from manju.core.video_prompt import (
    CAMERA_MOTION,
    build_video_prompt,
    camera_phrase,
    explain,
)


def _shot(**kw):
    base = {
        "index": 1,
        "scene": "院门外",
        "shot_type": "中景",
        "image_prompt": "大雪纷飞的夜晚，男人站在台阶下",
        "image_prompt_en": "snowy night, man standing below the gate",
        "action_en": "man slowly pushes the wooden door open",
        "env_motion": "snow falling heavily",
        "camera": "缓推",
        "emotion_en": "hesitant expression",
    }
    base.update(kw)
    return base


class TestCameraPhrase:
    """运镜映射：覆盖仓库里实际出现过的 8 种取值。

    取值来自 29 个 script.json 的统计：
        固定 280 / 缓推 112 / 横移 29 / 仰视 24 / 拉远 24 / 俯视 24 /
        过肩 5 / 特写 2
    """

    @pytest.mark.parametrize("cn", ["固定", "缓推", "横移", "仰视",
                                    "拉远", "俯视", "过肩", "特写"])
    def test_all_real_values_have_mapping(self, cn):
        """剧本里出现过的每种 camera 都要在表里有定义，不能漏。"""
        assert cn in CAMERA_MOTION

    @pytest.mark.parametrize("cn,expect", [
        ("缓推", "pushes in"),
        ("推近", "pushes in"),
        ("拉远", "pulls back"),
        ("横移", "pans slowly sideways"),
        ("跟拍", "follows the subject"),
        ("环绕", "orbits"),
    ])
    def test_motion_words(self, cn, expect):
        assert expect in camera_phrase(cn)

    @pytest.mark.parametrize("cn", ["固定", "仰视", "俯视", "过肩", "特写"])
    def test_static_or_angle_produces_no_motion(self, cn):
        """仰视/俯视/过肩/特写只是机位或景别，不是运动。

        为什么故意不写运镜词：首帧图已经把这个构图定死了，
        提示词再要求"仰拍"会让模型重新构图，反而把画面搞变形。
        """
        assert camera_phrase(cn) == ""

    def test_unknown_chinese_returns_empty(self):
        """没见过的中文机位，宁可返回空也不把中文塞进去。"""
        assert camera_phrase("绕圈") == ""

    def test_ascii_passthrough(self):
        assert camera_phrase("dolly in") == "dolly in"


class TestBuildPrompt:
    def test_contains_action_camera_env(self):
        text = build_video_prompt(_shot())
        assert "pushes the wooden door open" in text
        assert "pushes in" in text
        assert "snow falling heavily" in text

    def test_ascii_only(self):
        """关键：视频提示词里绝对不能有中文。

        火山方舟对中文也能跑，但中英混排会让模型理解跑偏，
        和 SDXL 那条铁律一致。
        """
        text = build_video_prompt(_shot(action_en="", env_motion="",
                                       camera="缓推"))
        assert all(ord(c) < 128 for c in text), text

    def test_chinese_action_translated(self):
        """没有 action_en 时，用 action 走翻译函数。"""
        def fake_tr(s, n=120):
            return "the man turns around slowly"

        text = build_video_prompt(_shot(action_en="", action="男人慢慢转身"),
                                  translate=fake_tr)
        assert "turns around" in text

    def test_chinese_without_translator_is_dropped(self):
        """翻不了就把这句丢掉，不塞中文。"""
        text = build_video_prompt(_shot(action_en="", action="男人慢慢转身",
                                        env_motion="", camera=""))
        assert "男人" not in text
        assert all(ord(c) < 128 for c in text)

    @pytest.mark.parametrize("shot_type", ["特写", "中景"])
    def test_emotion_added_for_close_and_medium(self, shot_type):
        text = build_video_prompt(_shot(shot_type=shot_type))
        assert "expression:" in text
        assert "hesitant" in text

    @pytest.mark.parametrize("shot_type", ["远景", "空镜", "死物"])
    def test_emotion_skipped_for_wide(self, shot_type):
        """远景加表情没意义（人也看不清），白占字数。"""
        text = build_video_prompt(_shot(shot_type=shot_type))
        assert "expression:" not in text

    def test_stability_anchor_always_present(self):
        """图生视频最常见的崩法是脸变形/衣服换掉，这几个词必须一直在。"""
        text = build_video_prompt(_shot())
        assert "consistent face and clothing" in text
        assert "steady" in text or "stable composition" in text

    def test_empty_shot_returns_empty(self):
        assert build_video_prompt({}) == ""
        assert build_video_prompt(None) == ""

    def test_static_dead_object_gets_anchor(self):
        """死物特写没有任何动作字段时，给一句"构图锁死"兜底。"""
        text = build_video_prompt({
            "shot_type": "死物", "camera": "固定",
            "action_en": "", "env_motion": "",
        })
        assert "framing stays locked" in text

    def test_max_chars_truncation_keeps_tail(self):
        long_action = ", ".join(["very long action phrase"] * 40)
        text = build_video_prompt(_shot(action_en=long_action), max_chars=200)
        assert len(text) <= 220          # 允许拼接逗号的一点溢出
        # 截断不能把稳定性锚点截掉
        assert "consistent face and clothing" in text
        assert "no morphing" in text

    def test_explain_lists_fields(self):
        rows = explain(_shot(), None)
        names = [r[0] for r in rows]
        assert names == ["action_en", "camera", "env_motion", "emotion_en"]
        # 中景应该有表情
        assert rows[3][1]


class TestClampDuration:
    def test_default(self):
        d, _why = vp.clamp_duration(None, max_sec=8)
        assert d == 4.0

    def test_respects_want(self):
        assert vp.clamp_duration(6, max_sec=8)[0] == 6.0

    def test_capped_by_config(self):
        d, why = vp.clamp_duration(15, max_sec=8)
        assert d == 8.0
        assert "上限" in why

    def test_floor(self):
        assert vp.clamp_duration(0.5, max_sec=8)[0] == 2.0

    def test_bad_input(self):
        assert vp.clamp_duration("not-a-number", max_sec=8)[0] == 4.0

    def test_big_cap_allows_long_take(self):
        """把上限调高后，15 秒长镜头就能真的算出来。

        这正是改造前做不到的事：orchestrator 里写死了 min(5.0)。
        """
        assert vp.clamp_duration(15, max_sec=15)[0] == 15.0


class TestJimengDuration:
    """引擎侧：want 不能被 JIMENG_DURATION 配置吞掉。"""

    def test_want_respected(self):
        from manju.plugins.video.jimeng import JimengVideo

        jm = JimengVideo()
        assert jm._duration(8) == 8

    def test_none_falls_back_to_config(self):
        from manju import config
        from manju.plugins.video.jimeng import JimengVideo

        jm = JimengVideo()
        assert jm._duration(None) == max(
            4, min(30, int(getattr(config, "JIMENG_DURATION", 4) or 4)))

    def test_floor_is_four(self):
        from manju.plugins.video.jimeng import JimengVideo

        assert JimengVideo()._duration(1) == 4


class TestVideoPromptSwitch:
    """VIDEO_PROMPT=off 能退回旧行为。"""

    def test_default_is_motion(self):
        from manju import config

        assert str(config.VIDEO_PROMPT).lower() == "motion"

    def test_off_returns_image_prompt(self, monkeypatch):
        from manju import config
        from manju.core import orchestrator

        monkeypatch.setattr(config, "VIDEO_PROMPT", "off")
        shot = _shot()
        out = orchestrator._video_prompt_for(shot)
        assert out == shot["image_prompt_en"]

    def test_motion_returns_new_prompt(self, monkeypatch):
        from manju import config
        from manju.core import orchestrator

        monkeypatch.setattr(config, "VIDEO_PROMPT", "motion")
        out = orchestrator._video_prompt_for(_shot())
        assert "pushes the wooden door open" in out
        assert "consistent face and clothing" in out
