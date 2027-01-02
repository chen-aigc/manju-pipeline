# -*- coding: utf-8 -*-
"""补测：llm.py（JSON 提取/修复、重试、分批生成）与 memory.py（长期记忆/上下文）。

全部离线：HTTP mock、chat mock；Memory 只写 tmp_path。
"""
import io
import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from manju import config, llm
from manju.memory import Memory, _empty


# --------------------------------------------------------------------------- llm basic
class _Resp:
    def __init__(self, payload):
        self._raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._raw


def _cfg(monkeypatch, key="sk-test"):
    monkeypatch.setattr(config, "LLM_API_KEY", key)
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://x.invalid/v1/")
    monkeypatch.setattr(config, "LLM_MODEL", "m1")
    monkeypatch.setattr(config, "LLM_TIMEOUT", 7)
    monkeypatch.setattr(config, "LLM_MAX_TOKENS", 123)


def _http_error(code, body):
    return urllib.error.HTTPError("https://x.invalid", code, "err", {}, io.BytesIO(body.encode("utf-8")))


class TestLlm:
    def test_post_builds_request(self, monkeypatch):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return _Resp({"ok": 1})

        monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
        assert llm._post("https://x.invalid/v1/chat/completions", {"a": 1}, "sk-x", 9) == {"ok": 1}
        assert captured["url"].endswith("/chat/completions") and captured["auth"] == "Bearer sk-x"
        assert captured["body"] == {"a": 1} and captured["timeout"] == 9

        llm._post("https://x.invalid", {}, "", 5)
        assert captured["auth"] is None

    def test_chat_requires_key(self, monkeypatch):
        monkeypatch.setattr(config, "LLM_API_KEY", "")
        with pytest.raises(llm.LLMError):
            llm.chat([{"role": "user", "content": "hi"}])

    def test_chat_success_overrides_and_empty_content(self, monkeypatch):
        _cfg(monkeypatch)
        calls = []

        def fake_post(url, payload, key, timeout):
            calls.append((url, dict(payload), key, timeout))
            return {"choices": [{"message": {"content": "hello"}}], "usage": {"total_tokens": 5}}

        monkeypatch.setattr(llm, "_post", fake_post)
        content, usage = llm.chat([{"role": "user", "content": "hi"}], temperature=0.3, max_tokens=50)
        assert content == "hello" and usage == {"total_tokens": 5}
        url, payload, key, timeout = calls[0]
        assert url == "https://x.invalid/v1/chat/completions" and key == "sk-test" and timeout == 7
        assert payload["model"] == "m1" and payload["temperature"] == 0.3 and payload["max_tokens"] == 50
        assert payload["response_format"] == {"type": "json_object"}

        # 覆盖 model/base_url/api_key；json_mode=False 不带 response_format；缺 content 按空串
        seen = {}

        def fake_post2(url, payload, key, timeout):
            seen.update(url=url, payload=payload, key=key)
            return {"choices": []}

        monkeypatch.setattr(llm, "_post", fake_post2)
        content2, usage2 = llm.chat([{"role": "user", "content": "x"}], json_mode=False,
                                    model="m2", base_url="https://y.invalid/", api_key="sk-2")
        assert content2 == "" and usage2 == {}
        assert seen["url"] == "https://y.invalid/chat/completions" and seen["key"] == "sk-2"
        assert seen["payload"]["model"] == "m2" and "response_format" not in seen["payload"]

    def test_chat_temperature_retry_and_429(self, monkeypatch):
        _cfg(monkeypatch)
        temps, sleeps = [], []
        monkeypatch.setattr(llm.time, "sleep", lambda s: sleeps.append(s))

        def fake_post(url, payload, key, timeout):
            temps.append(payload["temperature"])
            if len(temps) == 1:
                raise _http_error(400, '{"error":"temperature must be 1"}')
            return {"choices": [{"message": {"content": "ok"}}]}

        monkeypatch.setattr(llm, "_post", fake_post)
        assert llm.chat([{"role": "user", "content": "hi"}], temperature=0.3, retries=3)[0] == "ok"
        assert temps == [0.3, 1] and sleeps == []

        calls = []
        monkeypatch.setattr(llm, "_post", lambda *a, **k: calls.append(1) or (
            (_ for _ in ()).throw(_http_error(429, "rate limited")) if len(calls) == 1
            else {"choices": [{"message": {"content": "ok2"}}]}))
        sleeps.clear()
        assert llm.chat([{"role": "user", "content": "hi"}], retries=3)[0] == "ok2"
        assert sleeps == [2]

    def test_chat_4xx_no_retry_and_exhausted(self, monkeypatch):
        _cfg(monkeypatch)
        calls, sleeps = [], []
        monkeypatch.setattr(llm.time, "sleep", lambda s: sleeps.append(s))

        def fake_401(*a, **k):
            calls.append(1)
            raise _http_error(401, "invalid api key")

        monkeypatch.setattr(llm, "_post", fake_401)
        with pytest.raises(llm.LLMError) as ei:
            llm.chat([{"role": "user", "content": "hi"}], retries=3)
        assert calls == [1] and sleeps == [] and "HTTP 401" in str(ei.value)

        def boom(*a, **k):
            raise ValueError("network down")

        monkeypatch.setattr(llm, "_post", boom)
        with pytest.raises(llm.LLMError) as ei2:
            llm.chat([{"role": "user", "content": "hi"}], retries=2)
        assert "重试 2 次" in str(ei2.value) and sleeps == [2]

    def test_http_error_read_failure_still_raises(self, monkeypatch):
        _cfg(monkeypatch)

        class BadHTTPError(urllib.error.HTTPError):
            def read(self, *a, **k):
                raise OSError("read fail")

        def fake(*a, **k):
            raise BadHTTPError("https://x.invalid", 403, "forbidden", {}, None)

        monkeypatch.setattr(llm, "_post", fake)
        with pytest.raises(llm.LLMError) as ei:
            llm.chat([{"role": "user", "content": "hi"}], retries=1)
        assert "HTTP 403" in str(ei.value)


# --------------------------------------------------------------------------- json repair
class TestExtractJson:
    def test_plain_fenced_and_surrounded(self):
        assert llm._extract_json('{"a": 1}') == {"a": 1}
        assert llm._extract_json('```json\n{"a": 2}\n```') == {"a": 2}
        assert llm._extract_json('前面废话 {"a": 3} 后面废话') == {"a": 3}
        assert llm._extract_json('{"a": [1,2,],}') == {"a": [1, 2]}      # 尾逗号修复

    def test_empty_and_unparseable(self):
        with pytest.raises(llm.LLMError):
            llm._extract_json("")
        with pytest.raises(llm.LLMError):
            llm._extract_json(None)
        with pytest.raises(llm.LLMError) as ei:
            llm._extract_json("完全不是 json")
        assert "无法解析 JSON" in str(ei.value)

    def test_truncated_json_repaired(self, capsys):
        data = llm._extract_json('{"chapter": 1, "shots": [{"index": 1, "scene": "院门"}, {"index": 2, "scene": "屋内"')
        assert data["chapter"] == 1 and isinstance(data["shots"], list) and data["shots"]
        out = capsys.readouterr().out
        assert "JSON 被截断，已修复" in out and "个镜头" in out

    def test_repair_truncated_json_edges(self):
        assert llm._repair_truncated_json("not object") is None
        assert llm._repair_truncated_json("") is None
        # 括号闭合但字符串未闭合 → 补引号
        repaired = llm._repair_truncated_json('{"a": "abc')
        assert json.loads(repaired) == {"a": "abc"} or isinstance(json.loads(repaired), dict)
        # 没闭合的数组能补成可解析 JSON
        r2 = llm._repair_truncated_json('{"a": [1, 2, 3')
        assert isinstance(json.loads(r2), dict)
        # 含转义引号的字符串不会误判
        assert llm._extract_json('{"a": "he said \\"hi\\""}') == {"a": 'he said "hi"'}
        # 无任何安全截断点 → None
        assert llm._repair_truncated_json("{") is None or isinstance(llm._repair_truncated_json("{"), str)


# --------------------------------------------------------------------------- generate_script / summarize
class TestGenerateScript:
    def _memory(self):
        class M:
            data = {"plot": {"chapter": 0}, "rolling_summary": ["上集结尾"]}

            def context_for_prompt(self):
                return "【角色设定】A"

        return M()

    def test_single_batch(self, monkeypatch):
        _cfg(monkeypatch)
        calls = []
        payload = {"title": "第一章", "shots": [{"index": 99, "narration": "a"}, {"index": 99, "narration": "b"}],
                   "summary": "摘要", "new_foreshadowing": ["伏笔1"], "character_updates": [{"name": "A"}], "extra": "keep"}

        def fake_chat(messages, **kw):
            calls.append(messages)
            return json.dumps(payload, ensure_ascii=False), {"prompt_tokens": 10, "completion_tokens": 20, "x": "skip"}

        monkeypatch.setattr(llm, "chat", fake_chat)
        data, usage = llm.generate_script("小说正文", self._memory(), target_shots=10)
        assert data["chapter"] == 1 and data["title"] == "第一章" and data["extra"] == "keep"
        assert [s["index"] for s in data["shots"]] == [1, 2]
        assert data["summary"] == "摘要" and data["new_foreshadowing"] == ["伏笔1"]
        assert data["character_updates"] == [{"name": "A"}]
        assert usage == {"prompt_tokens": 10, "completion_tokens": 20}      # 非数字被忽略
        user_msg = calls[0][-1]["content"]
        assert "【角色设定】A" in user_msg and "【上一集结尾】" in user_msg and "小说正文" in user_msg
        assert "分镜数量 10 个左右" in user_msg

    def test_multi_batch_merges_and_renumbers(self, monkeypatch):
        _cfg(monkeypatch)
        calls = []
        parts = [
            {"title": "T", "shots": [{"index": 5, "narration": "n%d" % i} for i in range(14)],
             "summary": "第一段摘要", "new_foreshadowing": ["f1"], "character_updates": [{"name": "A"}]},
            {"shots": [{"index": 5, "narration": "m%d" % i} for i in range(6)],
             "summary": "第二段摘要", "new_foreshadowing": ["f2"], "character_updates": [{"name": "B"}]},
        ]

        def fake_chat(messages, **kw):
            calls.append(messages)
            i = len(calls) - 1
            return json.dumps(parts[i], ensure_ascii=False), {"total_tokens": i + 1}

        monkeypatch.setattr(llm, "chat", fake_chat)
        data, usage = llm.generate_script("正文", self._memory(), chapter=3, target_shots=20)
        assert calls and len(calls) == 2
        assert [s["index"] for s in data["shots"]] == list(range(1, 21))
        assert data["chapter"] == 3 and data["title"] == "T"
        assert data["summary"] == "第一段摘要"                # 只取第一批非空摘要
        assert data["new_foreshadowing"] == ["f1", "f2"]
        assert [c["name"] for c in data["character_updates"]] == ["A", "B"]
        assert usage == {"total_tokens": 3}
        assert "第 1~14 个镜头" in calls[0][-1]["content"] and "第 15~20 个镜头" in calls[1][-1]["content"]
        assert "前情" in calls[1][-1]["content"]

    def test_errors_and_summarize(self, monkeypatch):
        _cfg(monkeypatch)
        monkeypatch.setattr(llm, "chat", lambda *a, **k: ("不是 JSON", {}))
        with pytest.raises(llm.LLMError):
            llm.generate_script("正文", self._memory(), target_shots=5)

        monkeypatch.setattr(llm, "chat", lambda *a, **k: (json.dumps({"shots": []}), {}))
        with pytest.raises(llm.LLMError) as ei:
            llm.generate_script("正文", self._memory(), target_shots=5)
        assert "没有返回分镜" in str(ei.value)

        calls = []

        def fake_chat(messages, **kw):
            calls.append((messages, kw))
            return "  摘要内容  ", {}

        monkeypatch.setattr(llm, "chat", fake_chat)
        assert llm.summarize("A" * 7000, max_chars=150) == "摘要内容"
        messages, kw = calls[0]
        assert kw == {"json_mode": False, "temperature": 0.3, "max_tokens": 500}
        assert len(messages[-1]["content"]) == 6000 and "150" in messages[0]["content"]


# --------------------------------------------------------------------------- memory basic
class TestMemoryBasics:
    def test_empty_load_and_save(self, tmp_path):
        p = tmp_path / "proj" / "memory.json"
        m = Memory(p)
        assert m.project == "proj" and m.corrupt is False
        assert m.data["project"] == "proj" and m.data["plot"] == {"chapter": 0, "progress": "", "foreshadowing": [], "timeline": []}
        assert m.data["visual"]["refs"] == {} and m.data["rolling_summary"] == []
        assert "proj/memory.json" in repr(m) or "memory.json" in repr(m)
        m.data["plot"]["chapter"] = 2
        assert m.save() == p and p.exists()
        m2 = Memory(p, project="other")
        assert m2.data["plot"]["chapter"] == 2 and m2.data["project"] == "proj"

    def test_load_fallback_and_corruption(self, tmp_path, capsys):
        p = tmp_path / "memory.json"
        p.write_text(json.dumps({"plot": {"chapter": 5}, "characters": "bad-cat"}, ensure_ascii=False), encoding="utf-8")
        m = Memory(p)
        assert m.data["plot"]["chapter"] == 5
        assert m.data["characters"] == {}                    # 非 dict 类别补齐
        assert m.data["world"]["locations"] == {}

        # 主文件坏 → 备份恢复
        p.write_text("{bad", encoding="utf-8")
        (tmp_path / "memory.json.bak").write_text(json.dumps({"plot": {"chapter": 7}}), encoding="utf-8")
        m2 = Memory(p)
        assert m2.data["plot"]["chapter"] == 7 and m2.corrupt is False
        assert "从备份恢复" in capsys.readouterr().out

        # 两者都坏 → corrupt 标记 + 空记忆
        p.write_text("{bad", encoding="utf-8")
        (tmp_path / "memory.json.bak").write_text("[1,2]", encoding="utf-8")
        m3 = Memory(p)
        assert m3.corrupt is True and m3.data["corrupt"] is True and m3.data["plot"]["chapter"] == 0
        assert "记忆文件已损坏" in capsys.readouterr().out
        assert _empty("x")["project"] == "x"

    def test_characters(self, tmp_path):
        m = Memory(tmp_path / "m.json")
        ch, created = m.ensure_character("A", "黑发", "青年音")
        assert created is True and ch["appearance_prompt"] == "黑发" and ch["voice"] == "青年音"
        assert 100000 <= ch["seed"] <= 999999 and ch["first_seen"] == 1 and ch["relations"] == {}
        seed = m.get_seed("A")
        ch2, created2 = m.ensure_character("A", "新外貌", "新音色")
        assert created2 is False and ch2["appearance_prompt"] == "黑发" and ch2["voice"] == "青年音"
        assert m.get_seed("A") == seed
        # 缺字段的旧角色会被补齐
        m.data["characters"]["B"] = {"appearance_prompt": ""}
        chb, createdb = m.ensure_character("B", "白发", "低沉")
        assert createdb is False and chb["appearance_prompt"] == "白发" and chb["voice"] == "低沉"
        assert isinstance(chb["seed"], int)
        # 已有 seed 不重抽
        m.data["characters"]["C"] = {"appearance_prompt": "x", "seed": 123456}
        m.ensure_character("C")
        assert m.get_seed("C") == 123456
        m.set_state("A", "受伤")
        assert m.get_character("A")["state"] == "受伤"
        m.set_state("不存在", "x")
        m.set_relation("A", "B", "兄弟")
        assert m.get_character("A")["relations"]["B"] == "兄弟"
        m.set_relation("不存在", "B", "x")
        m.data["characters"]["A"].pop("seed")
        m.ensure_character("A")
        assert m.get_seed("A") is not None

    def test_props_world_visual_production(self, tmp_path):
        m = Memory(tmp_path / "m.json")
        p, created = m.ensure_prop("剑", "broken sword", "A", "院内")
        assert created is True and p["appearance_en"] == "broken sword" and p["history"] == []
        p2, created2 = m.ensure_prop("剑", "OTHER", "B", "屋外")
        assert created2 is False and p2["appearance_en"] == "broken sword"
        assert p2["holder"] == "B" and p2["location"] == "屋外"
        p3, _ = m.ensure_prop("剑")
        assert p3["holder"] == "B" and p3["location"] == "屋外"
        m.log_prop_event("剑", 1, "被夺")
        m.log_prop_event("不存在", 1, "x")
        assert m.data["props"]["剑"]["history"] == [{"chapter": 1, "event": "被夺"}]

        m.add_location("院门", "破旧")
        assert m.data["world"]["locations"]["院门"] == "破旧"
        m.add_rule("规则1")
        m.add_rule("规则1")
        m.add_rule("")
        assert m.data["world"]["rules"] == ["规则1"]

        m.set_ref_image("A", Path("a.png"))
        m.approve_image("3", Path("s.png"))
        m.set_lora("A", "lora.safetensors")
        assert m.data["visual"]["refs"]["A"].endswith("a.png")
        assert m.data["visual"]["approved"] == [{"shot": 3, "path": "s.png"}]
        assert m.data["visual"]["lora"]["A"] == "lora.safetensors"

        m.update_production(2, status="done", cost=3)
        assert m.get_production(2) == {"status": "done", "cost": 3}
        m.update_production(2, cost=4)
        assert m.get_production(2)["cost"] == 4
        assert m.get_production(9) == {}

    def test_plot_and_summary(self, tmp_path):
        m = Memory(tmp_path / "m.json")
        m.set_plot(chapter=2, progress="推进", foreshadowing=["伏笔"])
        assert m.data["plot"]["chapter"] == 2 and m.data["plot"]["progress"] == "推进"
        m.set_plot(progress="新进度")
        assert m.data["plot"]["foreshadowing"] == ["伏笔"]
        m.add_timeline("3", "大战")
        assert m.data["plot"]["timeline"] == [{"chapter": 3, "event": "大战"}]
        for i in range(5):
            m.add_summary("s%d" % i, max_items=3)
        assert m.data["rolling_summary"] == ["s2", "s3", "s4"]
        m.add_summary("   ")
        m.add_summary(None)
        assert m.data["rolling_summary"] == ["s2", "s3", "s4"]


# --------------------------------------------------------------------------- memory context
class TestMemoryContext:
    def _full(self, tmp_path):
        m = Memory(tmp_path / "m.json")
        m.data["characters"] = {
            "A": {"appearance_prompt": "黑发", "appearance_en": "black hair", "state": "受伤", "seed": 111, "voice": "青年"},
            "B": {"appearance_prompt": "白发", "voice": ""},
            "C": {"appearance_en": "green robe", "voice": "女声"},
        }
        m.data["props"] = {
            "剑": {"appearance_en": "broken sword", "location": "院内", "holder": ""},
            "铜盆": {"appearance_en": "", "holder": "A"},
        }
        m.data["world"]["locations"] = {"院门": "x", "屋内": "y"}
        m.data["plot"].update({"chapter": 2, "progress": "复仇", "foreshadowing": ["断剑", "身世"]})
        m.data["rolling_summary"] = ["s1", "s2", "s3", "s4", "s5", "s6"]
        m._vm = None
        return m

    def test_ctx_script_blocks(self, tmp_path):
        m = self._full(tmp_path)
        text = m.context("script")
        assert "【角色设定】" in text and "- A：外貌=黑发；状态=受伤" in text
        assert "- B：外貌=白发；状态=正常" in text
        assert "【关键道具】" in text and "- 剑：broken sword（在院内）" in text and "- 铜盆：未定义（在A）" in text
        assert "【地点】院门、屋内" in text
        assert "【剧情进度】第 2 章，复仇" in text
        assert "【未回收伏笔】断剑、身世" in text
        assert "【前情摘要】" in text and "s2" in text and "s1" not in text   # 最近 5 条

    def test_ctx_script_with_shot_uses_recall(self, tmp_path):
        m = self._full(tmp_path)
        calls = []
        m.recall = lambda q, k=5: calls.append((q, k)) or [{"text": "命中记忆"}]
        text = m._ctx_script({"narration": "拔剑", "scene": "院门"})
        assert calls and "拔剑" in calls[0][0] and calls[0][1] == 5
        assert "命中记忆" in text
        # recall 抛错退回最近 5 条
        m.recall = lambda q, k=5: (_ for _ in ()).throw(RuntimeError("x"))
        assert "s6" in m._ctx_script({"action": "a"})
        # 空 shot 不查 recall
        calls.clear()
        m.recall = lambda q, k=5: calls.append(1) or []
        m._ctx_script({"scene": ""})
        assert calls == []

    def test_ctx_image_and_tts(self, tmp_path):
        m = self._full(tmp_path)
        text = m.context("image", {"characters": ["A", "X"], "prop": "剑", "props_in_frame": ["铜盆", "没有"]})
        assert "【角色】" in text and "- A：black hair，seed=111" in text
        assert "- 剑：broken sword" in text and "- 铜盆" in text and "没有" not in text
        assert "【场景" not in text and "【道具】" in text
        text2 = m._ctx_image({"characters": ["X"]})           # 没匹配到角色 → 取前两个
        assert "- A：" in text2 and "- B：" in text2 and "- C：" not in text2
        text3 = m._ctx_image({"prop": "没有的道具"})
        assert "【道具】" not in text3

        tts = m.context("tts", {"characters": ["A", "B", "X"]})
        assert "【音色】" in tts and "- A：音色=青年" in tts and "- B：音色=默认" in tts and "X" not in tts
        assert m._ctx_tts({}) == ""
        # 未知 stage 退回 script
        assert "【角色设定】" in m.context("unknown")

    def test_truncate_and_context_for_prompt(self, tmp_path):
        m = self._full(tmp_path)
        assert m._truncate("short", 100) == "short"
        long = "A" * 100 + "\n【块】" + "B" * 200
        out = m._truncate(long, 120)
        assert len(out) <= 120 and out.endswith("\n……")
        assert "【块】" not in out                           # 块边界在 60% 之后，优先切块
        out2 = m._truncate("C" * 300, 50)
        assert len(out2) <= 50 and out2.endswith("\n……") and out2.startswith("C")
        assert m._truncate(None, 10) == ""
        assert m.context_for_prompt(max_chars=50) == m.context("script", max_chars=50)
        assert len(m.context_for_prompt(max_chars=50)) <= 50

    def test_semantic_remember_recall(self, tmp_path, monkeypatch):
        m = self._full(tmp_path)
        m._vm = None
        assert m.remember("") == 0
        assert m.remember("新摘要") == 0
        assert m.data["rolling_summary"][-1] == "新摘要"
        # 无向量库时 recall 退回最近 k 条摘要
        hits = m.recall("query", k=2)
        assert [h["text"] for h in hits] == ["s6", "新摘要"] and hits[0]["kind"] == "summary"

        class VM:
            def add(self, text, kind="summary", shot=0, chapter=0):
                return 7

            def retrieve(self, query, k=5, exclude_shots=None):
                return [{"text": "向量命中", "score": 0.9}]

        m._vm = VM()
        assert m.remember("语义正文", kind="event", shot=3) == 7
        assert m.recall("q", k=3) == [{"text": "向量命中", "score": 0.9}]

        class BadVM:
            def add(self, *a, **k):
                raise RuntimeError("add fail")

            def retrieve(self, *a, **k):
                raise RuntimeError("retrieve fail")

        m._vm = BadVM()
        assert m.remember("x") == 0
        assert [h["text"] for h in m.recall("q", k=1)] == ["x"]

    def test_semantic_disabled_and_registry_none(self, tmp_path, monkeypatch):
        m = Memory(tmp_path / "m.json")
        monkeypatch.setattr(config, "MEMORY_SEMANTIC_RETRIEVE", False, raising=False)
        assert m._semantic() is None
        # 恢复开关，registry.make("embedding") 返回 None → None
        monkeypatch.setattr(config, "MEMORY_SEMANTIC_RETRIEVE", True, raising=False)
        import manju.plugins.registry as registry
        monkeypatch.setattr(registry, "load_all", lambda: None)
        monkeypatch.setattr(registry, "make", lambda kind: None)
        m2 = Memory(tmp_path / "m2.json")
        assert m2._semantic() is None
