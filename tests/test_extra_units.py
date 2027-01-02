# -*- coding: utf-8 -*-
"""补测：simhash / prop_lib / validate / scene_style / auto_fix / web.state。

这些模块之前完全没有测试（或被低覆盖）；全部离线，只写 tmp_path。
"""
import json
from types import SimpleNamespace

import pytest

from manju import config, image_gen
from manju.core import auto_fix, prop_lib, scene_style, simhash, validate


# --------------------------------------------------------------------------- simhash
class TestSimHash:
    def test_tokens(self):
        assert simhash._tokens("") == []
        assert simhash._tokens(None) == []
        assert simhash._tokens("A") == ["A"]
        grams = simhash._tokens("林越 受伤！")
        assert "林越" in grams and "越受" in grams and "受伤" in grams
        assert "林" in grams and "！" not in grams and " " not in grams
        assert simhash._tokens("a b") == ["ab", "a", "b"]

    def test_hash64_and_simhash_deterministic(self):
        assert simhash._hash64("林越") == simhash._hash64("林越")
        assert 0 <= simhash._hash64("林越") < (1 << 64)
        assert simhash.simhash("") == 0
        h = simhash.simhash("林越受伤了，剑掉在雪地里")
        assert h == simhash.simhash("林越受伤了，剑掉在雪地里")
        assert 0 <= h < (1 << 64)
        assert simhash.simhash("完全不同的另一句话") != h

    def test_hamming_and_is_duplicate(self):
        assert simhash.hamming(0, 0) == 0
        assert simhash.hamming(0, 1) == 1
        assert simhash.hamming((1 << 64) + 1, 0) == 1       # 高位被掩码裁掉
        assert simhash.hamming(0b1010, 0b0101) == 4
        assert simhash.is_duplicate(5, 5) is True
        assert simhash.is_duplicate(0, 0b1111, threshold=3) is False
        assert simhash.is_duplicate(0, 0b1111, threshold=4) is True

    def test_deduper_add_filter_len(self):
        d = simhash.SimHashDeduper(threshold=0)
        assert d.add("") is False and len(d) == 0
        assert d.add("林越受伤") is True
        assert d.add("林越受伤") is False
        assert d.add("林越又受伤了") is True
        assert len(d) == 2
        out = d.filter(["林越受伤", "新的一句", "新的一句", ""])
        assert out == ["新的一句"]
        assert len(d) == 3
        keys = simhash.SimHashDeduper(threshold=0).filter(["林越受伤", "林越又受伤了"])
        assert keys == ["林越受伤", "林越又受伤了"]      # 都是新 key（新的 deduper）
        assert simhash.SimHashDeduper().filter(None) == []


# --------------------------------------------------------------------------- prop_lib
class TestPropLib:
    def test_collect_prop_candidates(self):
        script = {"shots": [
            {"index": 1, "prop": "铜盆", "props_in_frame": ["铜盆", "剑", "手", "雪"]},
            {"index": 2, "props_in_frame": [" 铜盆 ", "", "剑"]},
            {"index": 3, "prop": "剑", "props_in_frame": ["金锁"]},
            {"index": 4, "props_in_frame": ["金锁"]},
        ]}
        got = prop_lib.collect_prop_candidates(script, min_shots=2)
        assert got == [
            {"name": "剑", "count": 3, "shots": [1, 2, 3]},
            {"name": "金锁", "count": 2, "shots": [3, 4]},
            {"name": "铜盆", "count": 2, "shots": [1, 2]},
        ], "按次数降序、同次数按名字；手/雪被 _NOT_PROPS 排除"
        skipped = prop_lib.collect_prop_candidates(script, min_shots=2, skip=["金锁"])
        assert [x["name"] for x in skipped] == ["剑", "铜盆"]
        only_one = prop_lib.collect_prop_candidates(script, min_shots=4)
        assert only_one == []
        assert prop_lib.collect_prop_candidates({}) == []
        # 同一镜里 prop 与 props_in_frame 重复只算一次
        s2 = {"shots": [{"index": 1, "prop": "铜盆", "props_in_frame": ["铜盆", "铜盆"]}]}
        assert prop_lib.collect_prop_candidates(s2, min_shots=1) == [{"name": "铜盆", "count": 1, "shots": [1]}]

    def test_build_props_memory(self):
        script = {"shots": [
            {"index": 1, "props_in_frame": ["铜盆", "剑"]},
            {"index": 2, "props_in_frame": ["铜盆", "剑"]},
            {"index": 3, "props_in_frame": ["剑"]},
        ]}
        existing = {
            "铜盆": {"appearance": "旧铜盆，有缺口"},
            "剑": {"appearance_en": "an old sword"},
            "名字不同": {"appearance": "x"},
        }
        out = prop_lib.build_props_memory(script, existing=existing, min_shots=2)
        assert set(out) == {"铜盆", "剑"}
        assert out["铜盆"] == {"appearance": "旧铜盆，有缺口", "count": 2, "shots": [1, 2]}
        assert out["剑"] == {"appearance": "an old sword", "count": 3, "shots": [1, 2, 3]}
        out2 = prop_lib.build_props_memory(script, existing={"铜盆": {"appearance_prompt": "p"}}, min_shots=2)
        assert out2["铜盆"]["appearance"] == "p" and out2["剑"]["appearance"] == ""

    def test_props_for_shot(self):
        props = {"铜盆": {"appearance": " 旧铜盆 "}, "剑": {"appearance": ""}}
        assert prop_lib.props_for_shot({"prop": "铜盆"}, None) == []
        shot = {"prop": "铜盆", "props_in_frame": ["铜盆", "剑", "不存在", ""]}
        got = prop_lib.props_for_shot(shot, props)
        assert got == [{"name": "铜盆", "appearance": "旧铜盆"}, {"name": "剑", "appearance": ""}]

    def test_sync_to_memory(self, tmp_path):
        assert prop_lib.sync_to_memory(tmp_path) == (0, 0)
        (tmp_path / "memory.json").write_text("{}", encoding="utf-8")
        assert prop_lib.sync_to_memory(tmp_path) == (0, 0)       # 没有 chapter_* 目录
        ch = tmp_path / "chapter_001"
        ch.mkdir()
        assert prop_lib.sync_to_memory(tmp_path) == (0, 0)       # 没有 script.json
        (tmp_path / "memory.json").write_text(json.dumps(
            {"props": {"铜盆": {"appearance": "旧外形"}}, "other": 1}, ensure_ascii=False), encoding="utf-8")
        (ch / "script.json").write_text(json.dumps({"shots": [
            {"index": 1, "props_in_frame": ["铜盆", "剑"]},
            {"index": 2, "props_in_frame": ["铜盆", "剑"]},
            {"index": 3, "props_in_frame": ["剑"]},
        ]}, ensure_ascii=False), encoding="utf-8")
        assert prop_lib.sync_to_memory(tmp_path, min_shots=2) == (2, 2)
        mem = json.loads((tmp_path / "memory.json").read_text(encoding="utf-8"))
        assert mem["other"] == 1
        assert mem["props"]["铜盆"]["appearance"] == "旧外形"
        assert mem["props"]["剑"]["appearance"] == ""


# --------------------------------------------------------------------------- validate
class TestValidate:
    def test_validate_name_valid(self):
        for name in ("项目一", "abc", "林越 受伤", "a-b_c.1", "x" * 64, " 正常 "):
            ok, msg = validate.validate_name(name)
            assert ok is True and msg == "", name

    @pytest.mark.parametrize("bad", [123, "", "   ", "a" * 65, "a/b", "a:b", "a*b", "a?b",
                                     "a|b", "a<b", "a>b", "a\"b", "con", "NUL", "Com1", ".abc",
                                     "abc.", "-abc", "12345", "a\x01b"])
    def test_validate_name_invalid(self, bad):
        ok, msg = validate.validate_name(bad, "项目名")
        assert ok is False and msg, repr(bad)

    def test_validate_username(self):
        assert validate.validate_username("abc_1") == (True, "")
        for bad in ("ab", "a" * 33, "a-b", "中文", "con", "", 123, "a b"):
            ok, msg = validate.validate_username(bad)
            assert ok is False and msg, repr(bad)

    def test_safe_filename(self):
        assert validate.safe_filename("") == "file"
        assert validate.safe_filename(None, "x") == "x"
        assert validate.safe_filename("a/b:c?d") == "a_b_c_d"
        assert validate.safe_filename("  ..  ") == "file"
        assert validate.safe_filename("con") == "file"
        assert validate.safe_filename("正常名字") == "正常名字"
        assert len(validate.safe_filename("x" * 200)) == 100

    def test_validate_int(self):
        assert validate.validate_int("5") == (True, 5)
        assert validate.validate_int("abc") == (False, "数值必须是整数")
        assert validate.validate_int(None) == (False, "数值必须是整数")
        assert validate.validate_int("abc", default=7) == (True, 7)
        assert validate.validate_int(-1, lo=0) == (False, "数值不能小于 0")
        assert validate.validate_int(99, hi=10) == (False, "数值不能大于 10")
        assert validate.validate_int(3, lo=0, hi=10) == (True, 3)
        # 有 default 时越界应被钳制并返回 (True, 值)，不能是嵌套元组
        assert validate.validate_int(-5, lo=0, default=7) == (True, 0)
        assert validate.validate_int(50, hi=10, default=7) == (True, 10)


# --------------------------------------------------------------------------- scene_style
class TestSceneStyle:
    def test_scene_style_forms(self):
        assert scene_style.scene_style({}, "山巅") == ""
        assert scene_style.scene_style(None, "山巅") == ""
        assert scene_style.scene_style({"scenes": {}}, "") == ""
        assert scene_style.scene_style({"scenes": []}, "山巅") == ""
        script = {"scenes": {
            "山巅": {"palette": "冷蓝调", "light": "黎明逆光", "weather": "薄雾", "mood": ""},
            "破屋": "  暖黄调，油灯侧光  ",
            "空": {},
            "奇怪": 123,
        }}
        assert scene_style.scene_style(script, "山巅") == "冷蓝调，黎明逆光，薄雾"
        assert scene_style.scene_style(script, "破屋") == "暖黄调，油灯侧光"
        assert scene_style.scene_style(script, "空") == ""
        assert scene_style.scene_style(script, "奇怪") == ""
        # 模糊匹配：场景名带前后缀 / 剧本 key 是场景名的子串
        assert scene_style.scene_style(script, "山巅之上") == "冷蓝调，黎明逆光，薄雾"
        assert scene_style.scene_style(script, "不存在") == ""

    def test_build_scene_clause(self):
        script = {"scenes": {"山巅": {"palette": "冷蓝调"}}}
        assert scene_style.build_scene_clause(script, {"scene": "山巅"}) == "场景色调统一为：冷蓝调"
        assert scene_style.build_scene_clause(script, {"scene": "屋内"}) == ""
        assert scene_style.build_scene_clause(script, {}) == ""

    def test_normalize_scenes(self):
        existing = {"山巅": "冷蓝调"}
        assert scene_style.normalize_scenes({"scenes": existing}) == existing
        script = {"shots": [{"scene": "山巅"}, {"scene": "破屋"}, {"scene": " 山巅 "}, {"scene": ""}, {}]}
        assert scene_style.normalize_scenes(script) == {"山巅": "", "破屋": ""}
        assert scene_style.normalize_scenes({}) == {}


# --------------------------------------------------------------------------- auto_fix
class _FakeIP:
    def __init__(self, mode="ok"):
        self.mode = mode
        self.config = {}
        self.calls = []

    def generate(self, pos, neg, idx, size, ref_image=None):
        from pathlib import Path
        self.calls.append({"pos": pos, "neg": neg, "idx": idx, "size": size, "refs": ref_image})
        out = Path(self.config["out_path"])
        if self.mode == "none":
            return None
        if self.mode == "raise":
            raise RuntimeError("gen boom")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"img")
        return SimpleNamespace(path=str(out))


class _FakeChecker:
    def __init__(self, items):
        self.items = items
        self.seen = []

    def __call__(self, *a, **k):
        return self

    def audit_batch(self, shots, mode="relative"):
        self.seen.append((shots, mode))
        return SimpleNamespace(items=self.items)


class TestAutoFix:
    def _setup(self, tmp_path, monkeypatch, items, ip_mode="ok"):
        monkeypatch.setattr(config, "AUTO_FIX_OUTLIERS", True)
        monkeypatch.setattr(config, "IMAGE_STYLE_SUFFIX", "水墨风", raising=False)
        monkeypatch.setattr(config, "image_gen_size", lambda: (512, 512))
        monkeypatch.setattr(image_gen, "build_prompts", lambda shot, mem: ("一只猫，", "负向"))
        ch = tmp_path / "chapter_001"
        (ch / "images").mkdir(parents=True)
        for i in (1, 2, 3):
            (ch / "images" / ("shot_%02d.png" % i)).write_bytes(b"x")
        ip = _FakeIP(ip_mode)
        orch = SimpleNamespace(chapter_dir=ch, memory=object(), p=lambda kind: ip,
                               _char_ref_path=lambda name: ("ref_" + name) if name == "甲" else None)
        script = {"shots": [{"index": i, "characters": ["甲", "乙", "丙", "丁"]} for i in (1, 2, 3)],
                  "scenes": {"山巅": "冷蓝调"}}
        for s in script["shots"]:
            s["scene"] = "山巅"
        checker = _FakeChecker(items)
        import manju.core.consistency as consistency_mod
        monkeypatch.setattr(consistency_mod, "ConsistencyChecker", checker)
        return orch, script, ip, checker

    def test_disabled(self, monkeypatch):
        monkeypatch.setattr(config, "AUTO_FIX_OUTLIERS", False)
        assert auto_fix.audit_and_fix(SimpleNamespace(), {"shots": []}) == {
            "checked": 0, "redo": 0, "failed": 0, "skipped": True}

    def test_missing_images_and_too_few(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "AUTO_FIX_OUTLIERS", True)
        orch = SimpleNamespace(chapter_dir=tmp_path / "ch")
        assert auto_fix.audit_and_fix(orch, {"shots": []})["error"] == "没有图"
        (tmp_path / "ch" / "images").mkdir(parents=True)
        (tmp_path / "ch" / "images" / "shot_01.png").write_bytes(b"x")
        r = auto_fix.audit_and_fix(orch, {"shots": [{"index": 1}]})
        assert r == {"checked": 1, "redo": 0, "failed": 0, "skipped": True}

    def test_no_outliers(self, tmp_path, monkeypatch):
        orch, script, ip, checker = self._setup(tmp_path, monkeypatch, [{"id": "shot_02", "level": "OK"}])
        r = auto_fix.audit_and_fix(orch, script)
        assert r == {"checked": 3, "redo": 0, "failed": 0, "outliers": []}
        assert checker.seen[0][1] == "relative" and len(checker.seen[0][0]) == 3
        assert ip.calls == []

    def test_redo_one_success_with_style_clause_and_refs(self, tmp_path, monkeypatch):
        orch, script, ip, checker = self._setup(tmp_path, monkeypatch, [
            {"id": "shot_01", "level": "WARN"}, {"id": "shot_02", "level": "OK"}])
        r = auto_fix.audit_and_fix(orch, script, threshold="WARN")
        assert r == {"checked": 3, "redo": 1, "failed": 0, "outliers": [1]}
        call = ip.calls[0]
        assert call["pos"] == "一只猫，水墨风，场景色调统一为：冷蓝调"
        assert call["neg"] == "负向" and call["idx"] == -1 and call["size"] == (512, 512)
        assert call["refs"] == ["ref_甲"]           # 乙/丙/丁 没有定妆照；最多 3 个
        assert ip.config["use_ref"] is True and ip.config["max_retry"] == 3
        assert ip.config["out_path"].endswith("shot_01.png")

    def test_threshold_fail_only_and_no_plugin(self, tmp_path, monkeypatch):
        orch, script, ip, checker = self._setup(tmp_path, monkeypatch, [
            {"id": "shot_01", "level": "WARN"}, {"id": "shot_02", "level": "FAIL"}])
        r = auto_fix.audit_and_fix(orch, script, threshold="FAIL")
        assert r["outliers"] == [2] and r["redo"] == 1
        orch2 = SimpleNamespace(chapter_dir=orch.chapter_dir, memory=object(), p=lambda kind: None,
                                _char_ref_path=lambda n: None)
        r2 = auto_fix.audit_and_fix(orch2, script, threshold="FAIL")
        assert r2["error"] == "没有图像插件" and r2["redo"] == 0

    def test_redo_failed_and_exception(self, tmp_path, monkeypatch):
        orch, script, ip, checker = self._setup(tmp_path, monkeypatch, [{"id": "shot_01", "level": "WARN"}], ip_mode="none")
        assert auto_fix.audit_and_fix(orch, script)["failed"] == 1
        orch2, script2, ip2, checker2 = self._setup(tmp_path / "b", monkeypatch, [{"id": "shot_01", "level": "WARN"}], ip_mode="raise")
        r = auto_fix.audit_and_fix(orch2, script2)
        assert r["failed"] == 1 and r["redo"] == 0

    def test_redo_one_indices_and_checker_error(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "AUTO_FIX_OUTLIERS", True)
        monkeypatch.setattr(image_gen, "build_prompts", lambda shot, mem: ("p", "n"))
        ip = _FakeIP()
        orch = SimpleNamespace(chapter_dir=tmp_path, memory=object(), _char_ref_path=lambda n: None)
        assert auto_fix._redo_one(orch, ip, {}, {"index": 0}) is False
        assert auto_fix.audit_and_fix(orch, {"shots": []})["error"] == "没有图"

        # ConsistencyChecker 抛错
        monkeypatch.setattr(config, "AUTO_FIX_OUTLIERS", True)
        ch = tmp_path / "ch"
        (ch / "images").mkdir(parents=True)
        for i in (1, 2, 3):
            (ch / "images" / ("shot_%02d.png" % i)).write_bytes(b"x")
        import manju.core.consistency as consistency_mod

        def bad(*a, **k):
            raise RuntimeError("checker down")

        monkeypatch.setattr(consistency_mod, "ConsistencyChecker", bad)
        r = auto_fix.audit_and_fix(SimpleNamespace(chapter_dir=ch), {"shots": [{"index": i} for i in (1, 2, 3)]})
        assert "checker down" in r["error"]


# --------------------------------------------------------------------------- web.state
class TestWebState:
    def _patch(self, monkeypatch, running_lists, cancel_results, busy_seq):
        from manju.web import state
        from manju.core import runtime as runtime_mod

        seq = iter(running_lists)

        class FakeRuntime:
            def running_jobs(self):
                return next(seq)

            def is_busy(self):
                return next(busy_iter)

        class FakeManager:
            def cancel(self, jid):
                return cancel_results[jid]

        busy_iter = iter(busy_seq)
        monkeypatch.setattr(runtime_mod, "runtime", FakeRuntime())
        monkeypatch.setattr(state, "manager", FakeManager())
        return state

    def test_no_running_jobs(self, monkeypatch):
        state = self._patch(monkeypatch, [[]], {}, [])
        assert state.cancel_all_running() == (True, "没有运行中的任务", [])

    def test_cancel_all_success(self, monkeypatch):
        state = self._patch(monkeypatch, [["a", "b"]], {"a": (True, "ok"), "b": (True, "ok")}, [False])
        assert state.cancel_all_running() == (True, "已取消 2 个任务", ["a", "b"])

    def test_cancel_partial_and_exception(self, monkeypatch):
        state = self._patch(monkeypatch, [["a", "b", "c"]],
                            {"a": (False, "busy"), "b": RuntimeError("boom")}, [False])

        def cancel(jid):
            r = {"a": (False, "busy"), "b": RuntimeError("boom"), "c": (True, "ok")}[jid]
            if isinstance(r, Exception):
                raise r
            return r

        state.manager = SimpleNamespace(cancel=cancel)
        assert state.cancel_all_running() == (True, "已取消 1 个任务", ["c"])

    def test_wait_until_not_busy(self, monkeypatch):
        state = self._patch(monkeypatch, [["a"]], {"a": (True, "ok")}, [True, False])
        monkeypatch.setattr(state.time, "sleep", lambda s: None)
        assert state.cancel_all_running(wait_seconds=5) == (True, "已取消 1 个任务", ["a"])

    def test_timeout(self, monkeypatch):
        state = self._patch(monkeypatch, [["a"], ["a"]], {"a": (True, "ok")}, [True])
        assert state.cancel_all_running(wait_seconds=0) == (False, "取消超时，仍有 1 个任务在跑", ["a"])
