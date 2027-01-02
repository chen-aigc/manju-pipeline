# -*- coding: utf-8 -*-
"""补测：char_views（角色三视图）与 story_state（剧情状态追踪）。

全部离线：图片用 PIL 现造小图；StoryState 只写 tmp_path。
"""
import json
import os
import time
from pathlib import Path

import pytest
from PIL import Image

from manju.core import char_views, story_state


def _img(path, size=(20, 40), color=(120, 80, 40)):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


# --------------------------------------------------------------------------- char_views
class TestFindViews:
    def test_missing_dir_and_empty(self, tmp_path):
        assert char_views.find_views(tmp_path / "nope", "月白") == {}
        assert char_views.find_views(tmp_path, "月白") == {}

    def test_subdir_priority_and_variants(self, tmp_path):
        sub = tmp_path / "月白"
        _img(sub / "front.png")
        _img(sub / "side_v2.jpg")
        _img(sub / "back-01.webp")
        (sub / "front.txt").write_text("x", encoding="utf-8")
        got = char_views.find_views(tmp_path, "月白")
        assert set(got) == {"front", "side", "back"}
        assert got["front"].name == "front.png"
        assert got["side"].name == "side_v2.jpg"
        assert got["back"].name == "back-01.webp"

    def test_subdir_sorted_pick_and_partial_falls_back_to_flat(self, tmp_path):
        sub = tmp_path / "月白"
        _img(sub / "front_b.png")
        _img(sub / "front_a.png")          # sorted 取第一个 → front_a
        got = char_views.find_views(tmp_path, "月白")
        assert got["front"].name == "front_a.png"
        # 平铺补齐 side / back
        _img(tmp_path / "月白_三视图_side.png")
        _img(tmp_path / "月白 back.png")
        got2 = char_views.find_views(tmp_path, "月白")
        assert set(got2) == {"front", "side", "back"}
        assert got2["side"].name == "月白_三视图_side.png"
        assert got2["back"].name == "月白 back.png"

    def test_flat_priority_order_and_extensions(self, tmp_path):
        _img(tmp_path / "月白_front.jpg")
        _img(tmp_path / "月白_三视图_front.png")   # 三视图_ 优先级更高
        _img(tmp_path / "月白_side.png")
        (tmp_path / "月白_back.txt").write_text("x", encoding="utf-8")   # 扩展名不认
        got = char_views.find_views(tmp_path, "月白")
        assert got["front"].name == "月白_三视图_front.png"
        assert got["side"].name == "月白_side.png"
        assert "back" not in got

    def test_has_views(self, tmp_path):
        assert char_views.has_views(tmp_path, "月白") is False
        _img(tmp_path / "月白_front.png")
        assert char_views.has_views(tmp_path, "月白") is False
        _img(tmp_path / "月白_side.png")
        assert char_views.has_views(tmp_path, "月白") is True
        assert char_views.has_views(tmp_path, "月白", min_count=3) is False


class TestBuildSheet:
    def test_no_pil_returns_none(self, monkeypatch, tmp_path):
        monkeypatch.setattr(char_views, "Image", None)
        assert char_views.build_sheet(tmp_path, "月白") is None

    def test_fewer_than_two_views_returns_none(self, tmp_path):
        _img(tmp_path / "月白_front.png")
        assert char_views.build_sheet(tmp_path, "月白") is None
        assert char_views.build_sheet(tmp_path, "不存在") is None

    def test_sheet_size_and_subdir_output(self, tmp_path):
        sub = tmp_path / "月白"
        _img(sub / "front.png", (20, 40))
        _img(sub / "side.png", (30, 20))
        _img(sub / "back.png", (40, 40))
        out = char_views.build_sheet(tmp_path, "月白", gap=5)
        assert out == sub / "月白_sheet.png" and out.exists()
        im = Image.open(out)
        # 高度统一到最小 20：宽度 10/30/20，总和 60 + gap 5*2 = 70
        assert im.size == (70, 20)

    def test_flat_output_custom_name_and_corrupt_image_skipped(self, tmp_path):
        _img(tmp_path / "月白_front.png", (20, 40))
        _img(tmp_path / "月白_side.png", (20, 40))
        bad = tmp_path / "月白_back.png"
        bad.write_bytes(b"not-image")
        out = char_views.build_sheet(tmp_path, "月白", out_name="custom.png")
        assert out == tmp_path / "custom.png" and out.exists()
        assert Image.open(out).size == (40, 40)      # 坏图被跳过，只剩两张

        # 只有一张有效图（另一张坏）→ None
        (tmp_path / "月白_side.png").write_bytes(b"bad")
        assert char_views.build_sheet(tmp_path, "月白") is None


class TestGetOrBuildSheet:
    def test_fewer_views_and_cache_rebuild(self, tmp_path):
        assert char_views.get_or_build_sheet(tmp_path, "月白") is None
        a = _img(tmp_path / "月白_front.png")
        b = _img(tmp_path / "月白_side.png")
        out = char_views.get_or_build_sheet(tmp_path, "月白")
        assert out == tmp_path / "月白_sheet.png" and out.exists()
        # 缓存命中：返回同一文件
        assert char_views.get_or_build_sheet(tmp_path, "月白") == out
        # 视图比拼图新 → 重拼
        out_m = out.stat().st_mtime
        os.utime(a, (time.time() + 5, time.time() + 5))
        out2 = char_views.get_or_build_sheet(tmp_path, "月白")
        assert out2 == out and out.stat().st_mtime >= out_m
        # force=True 也会重拼
        assert char_views.get_or_build_sheet(tmp_path, "月白", force=True) == out


# --------------------------------------------------------------------------- story_state
class TestStoryState:
    def _state(self, tmp_path, data=None, rules_path=None):
        p = tmp_path / "state.json"
        if data is not None:
            p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return story_state.StoryState(p, rules_path=rules_path)

    def test_empty_load_and_rules(self, tmp_path):
        st = self._state(tmp_path)
        assert st.data == {"chapter": 0, "shots": {}, "updated_at": ""}
        assert st.rules == story_state.DEFAULT_RULES
        assert repr(st).startswith("<StoryState ")

        bad = tmp_path / "rules.json"
        bad.write_text("{bad", encoding="utf-8")
        assert story_state.StoryState(tmp_path / "s2.json", rules_path=bad).rules == story_state.DEFAULT_RULES
        assert story_state.StoryState(tmp_path / "s3.json", rules_path=tmp_path / "missing.json").rules == story_state.DEFAULT_RULES
        good = tmp_path / "rules_good.json"
        custom = {"rules": [{"name": "x", "field": "clothing", "persist": True}]}
        good.write_text(json.dumps(custom), encoding="utf-8")
        assert story_state.StoryState(tmp_path / "s4.json", rules_path=good).rules == custom

    def test_record_save_bak_and_load_fallback(self, tmp_path):
        st = self._state(tmp_path)
        chars = {"林越": {"clothing": "青衣"}}
        st.record_shot("shot_001", chars, scene="院门", light="冷", events=["包扎"], image="a.png")
        p = st.path
        assert p.exists() and not st.new.exists()
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["shots"]["shot_001"]["characters"] == chars
        assert data["shots"]["shot_001"]["image"] == "a.png"
        assert data["shots"]["shot_001"]["events"] == ["包扎"]
        assert data["updated_at"]
        # 第二次保存会把旧文件挪到 .bak
        st.record_shot("shot_002", {"月白": {"wounds": ["手伤"]}})
        assert st.bak.exists()
        # 主文件损坏时从 .bak 恢复
        p.write_text("{broken", encoding="utf-8")
        st2 = story_state.StoryState(p)
        assert "shot_001" in st2.data["shots"] and "shot_002" not in st2.data["shots"]
        # 两者都坏 → 空状态
        st.bak.write_text("{bad", encoding="utf-8")
        st3 = story_state.StoryState(p)
        assert st3.data["shots"] == {}
        # 非 dict JSON 也会被跳过
        p.write_text("[1,2]", encoding="utf-8")
        assert story_state.StoryState(p).data["shots"] == {}

    def test_prev_shot(self, tmp_path):
        st = self._state(tmp_path)
        assert st.prev_shot("shot_001") is None
        st.data["shots"] = {"shot_002": {}, "shot_001": {}, "shot_003": {}}
        assert st.prev_shot("shot_002") == "shot_001"
        assert st.prev_shot("shot_001") is None
        assert st.prev_shot("shot_999") == "shot_003"   # 找不到取最后一个
        assert st.get_shot("nope") == {}

    def test_build_prompt_persist_and_events(self, tmp_path):
        st = self._state(tmp_path)
        st.data["shots"] = {
            "shot_001": {"characters": {
                "林越": {"clothing": "青衣", "wounds": ["脸上有血"], "dirt": ["雪"],
                         "hair_state": "束起", "emotion": "悲伤"},
                "月白": {"wounds": []},
            }, "light": "冷蓝夜色", "location": "院门外", "events": ["包扎"]},
        }
        addon, warnings = st.build_prompt("shot_002", ["林越", "月白", "新人"])
        assert "林越 保持 clothing：青衣" in addon
        assert "林越 保持 wounds" not in addon                 # 包扎 清除了 wounds
        assert "林越 保持 dirt：雪" in addon
        assert "林越 保持 hair_state：束起" in addon
        assert "emotion" not in addon                           # 没配 persist 规则的不传
        assert "光线保持：冷蓝夜色" in addon and "地点：院门外" in addon
        assert warnings == ["角色 新人 在上一镜没有记录，无法传递状态"]

        # extra_events 也能清除：换装 清掉 clothing；列表多值用 、 连接
        st.data["shots"]["shot_001"]["characters"]["林越"]["wounds"] = ["伤A", "伤B"]
        addon2, _ = st.build_prompt("shot_002", ["林越"], extra_events=["换装"])
        assert "clothing" not in addon2 and "wounds" not in addon2
        st.data["shots"]["shot_001"]["events"] = []
        addon3, _ = st.build_prompt("shot_002", ["林越"])
        assert "林越 保持 wounds：伤A、伤B" in addon3

        # 没有上一镜
        assert st.build_prompt("shot_001", ["林越"]) == ("", [])

    def test_build_prompt_custom_rules(self, tmp_path):
        rules = tmp_path / "r.json"
        rules.write_text(json.dumps({"rules": [
            {"field": "clothing", "persist": False},
            {"field": "wounds", "persist": True, "cleared_by": []},
        ]}), encoding="utf-8")
        st = self._state(tmp_path, data={"shots": {"s1": {"characters": {"A": {"clothing": "c", "wounds": ["w"]}}}}},
                         rules_path=rules)
        addon, _ = st.build_prompt("s2", ["A"])
        assert "clothing" not in addon and "A 保持 wounds：w" in addon

    def test_check_conflicts(self, tmp_path):
        st = self._state(tmp_path)
        assert st.check_conflicts("shot_001", {"characters": {"A": {"clothing": "x"}}}) == []
        st.data["shots"]["shot_001"] = {"characters": {
            "A": {"clothing": "青衣", "wounds": ["伤"]},
            "B": {"clothing": "白衣"},
        }}
        # 相同不冲突；没有变化字段不冲突
        assert st.check_conflicts("shot_002", {"characters": {"A": {"clothing": "青衣", "wounds": ["伤"]}}}) == []
        # 改了 clothing 但没有换装事件 → 冲突
        conflicts = st.check_conflicts("shot_002", {"characters": {"A": {"clothing": "黑衣", "wounds": ["伤"]}}})
        assert len(conflicts) == 1
        c = conflicts[0]
        assert c["character"] == "A" and c["field"] == "clothing" and c["prev"] == "青衣" and c["new"] == "黑衣"
        assert "服装" in c["reason"]
        # 有换装事件 → 允许
        assert st.check_conflicts("shot_002", {"characters": {"A": {"clothing": "黑衣", "wounds": ["伤"]}}, "events": ["换装"]}) == []
        # 从无到有也算变化
        cs = st.check_conflicts("shot_002", {"characters": {"B": {"clothing": "白衣", "wounds": ["新伤"]}}})
        assert len(cs) == 1 and cs[0]["field"] == "wounds" and cs[0]["prev"] is None
        # 上一镜没有的角色跳过；没有 characters 字段
        assert st.check_conflicts("shot_002", {"characters": {"C": {"clothing": "x"}}}) == []
        assert st.check_conflicts("shot_002", {}) == []

    def test_summary(self, tmp_path):
        st = self._state(tmp_path)
        st.data["shots"] = {
            "shot_002": {"scene": "屋内", "characters": {"A": {"clothing": "白衣"}}},
            "shot_001": {"scene": "院门", "characters": {"A": {"clothing": "青衣", "wounds": ["伤A", "伤B"]},
                                                          "B": {}}},
        }
        s = st.summary()
        assert s.splitlines()[0] == "shot_001 | 院门 | A(青衣,伤:伤A/伤B)"
        assert s.splitlines()[1] == "shot_002 | 屋内 | A(白衣)"
