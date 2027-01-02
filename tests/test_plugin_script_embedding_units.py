# -*- coding: utf-8 -*-
"""脚本 / 向量化插件离线单测：deepseek、openai 兼容脚本、本地/云端向量化。

为什么单独成文件：
    这些模块要么直接发 HTTP、要么会在首次调用时加载/下载本地模型，
    全部出口都必须在测试里替换掉：HTTP mock、模型对象伪造成普通对象。
    本地模型测试通过 sys.modules 注入假的 sentence_transformers，
    既不打真实 HuggingFace，也不依赖本机是否装了 torch。
"""
import base64
import builtins
import hashlib
import io
import json
import sys
import types
import urllib.error
from pathlib import Path

import pytest

from manju import config, llm
from manju.core.cost import to_si
from manju.plugins.base import ProviderError
from manju.plugins.embedding import local as local_mod
from manju.plugins.embedding.local import LocalSTEmbedding
from manju.plugins.embedding.openai_compat import (
    DoubaoEmbedding,
    MockEmbedding,
    OpenAIEmbedding,
    QwenEmbedding,
    SiliconFlowEmbedding,
)
from manju.plugins.embedding.vision import (
    SiliconFlowVisionEmbedding,
    image_to_data_url,
)
from manju.plugins.script.deepseek import DeepSeekScript
from manju.plugins.script.openai_compat import (
    DoubaoScript,
    GlmScript,
    KimiScript,
    OllamaScript,
    OpenAIScript,
    QwenScript,
    SiliconFlowScript,
)


@pytest.fixture(autouse=True)
def _isolate_hf_offline_flags(monkeypatch):
    """_load() 会 setdefault 三个 HuggingFace 开关，测试后要恢复。

    不恢复的话，同进程后续测试会继承离线标志，掩盖真实的联网行为。
    """
    for flag in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
                 "HF_HUB_DISABLE_SYMLINKS_WARNING"):
        monkeypatch.delenv(flag, raising=False)
    yield


# --------------------------------------------------------------------------- 公共替身
class _Resp:
    """urlopen 的最小替身：既能当上下文管理器，也能被直接 read()。"""

    def __init__(self, payload, status=200):
        if isinstance(payload, bytes):
            self._raw = payload
        else:
            self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._raw


def _http_error(code, body):
    return urllib.error.HTTPError(
        "https://x.invalid", code, "err", {},
        io.BytesIO(body.encode("utf-8")))


def _block_import(monkeypatch, name):
    """让某个模块的 import 必失败，用来测可选依赖缺失分支。"""
    real_import = builtins.__import__

    def fake_import(target, *args, **kwargs):
        if target == name or target.startswith(name + "."):
            raise ImportError("blocked " + name)
        return real_import(target, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


class _Memory:
    """只记录调用的假记忆对象，避免测试碰真实 projects/ 下的记忆文件。"""

    def __init__(self, context="记忆上下文", fail_context=False, fail_write=False):
        self.context_text = context
        self.fail_context = fail_context
        self.fail_write = fail_write
        self.calls = []

    def context(self, kind):
        self.calls.append(("context", kind))
        if self.fail_context:
            raise RuntimeError("context broken")
        return self.context_text

    def set_plot(self, **kwargs):
        self.calls.append(("set_plot", kwargs))
        if self.fail_write:
            raise RuntimeError("set_plot broken")

    def add_summary(self, text):
        self.calls.append(("add_summary", text))
        if self.fail_write:
            raise RuntimeError("add_summary broken")


# --------------------------------------------------------------------------- deepseek 脚本
class TestDeepSeekScript:
    def test_available_and_cost(self, monkeypatch):
        monkeypatch.setattr(config, "LLM_API_KEY", "")
        assert DeepSeekScript({}).available() is False
        monkeypatch.setattr(config, "LLM_API_KEY", "sk-test")
        assert DeepSeekScript({}).available() is True
        assert DeepSeekScript({}).cost_estimate() == to_si("0.5")

    def test_generate_requires_key(self, monkeypatch):
        monkeypatch.setattr(config, "LLM_API_KEY", "")
        with pytest.raises(ProviderError) as ei:
            DeepSeekScript({}).generate("src", "mem", 1, 40)
        assert ei.value.provider == "deepseek" and ei.value.retryable is False

    def test_generate_passes_arguments_and_returns_cost(self, monkeypatch):
        monkeypatch.setattr(config, "LLM_API_KEY", "sk-test")
        captured = {}

        def fake_generate(source, memory, chapter=None, target_shots=70):
            captured.update(source=source, memory=memory, chapter=chapter,
                            target_shots=target_shots)
            return ({"shots": [{"scene": "a"}]},
                    {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000})

        monkeypatch.setattr(llm, "generate_script", fake_generate)
        res = DeepSeekScript({}).generate("src", "mem", 3, None)
        # target_shots 缺省时落到 40，不能把 None 传给 llm
        assert captured == {"source": "src", "memory": "mem", "chapter": 3,
                            "target_shots": 40}
        assert res.data == {"shots": [{"scene": "a"}]}
        assert res.cost.amount_si == 100_000
        assert res.cost.source.value == "api_return"
        assert res.cost.detail["prompt_tokens"] == 1_000_000
        assert res.cost.detail["completion_tokens"] == 1_000_000
        assert res.elapsed >= 0

        DeepSeekScript({}).generate("src", "mem", 3, 25)
        assert captured["target_shots"] == 25

    def test_generate_wraps_llm_failure(self, monkeypatch):
        monkeypatch.setattr(config, "LLM_API_KEY", "sk-test")

        def boom(*a, **k):
            raise llm.LLMError("upstream 502")

        monkeypatch.setattr(llm, "generate_script", boom)
        with pytest.raises(ProviderError) as ei:
            DeepSeekScript({}).generate("src", "mem", 1, 40)
        assert "剧本生成失败" in str(ei.value) and "upstream 502" in str(ei.value)
        assert ei.value.provider == "deepseek"

    def test_cost_uses_config_prices(self):
        p = DeepSeekScript({"price_input": 1.0, "price_output": 2.0})
        cost = p._cost({"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000})
        assert cost.amount_si == 30_000
        assert cost.detail == {
            "prompt_tokens": 1_000_000, "completion_tokens": 1_000_000,
            "price_input": 1.0, "price_output": 2.0}
        # 缺字段按 0 处理，不能因为 usage 不完整就抛异常
        assert p._cost({"prompt_tokens": 1_000_000}).amount_si == 10_000
        assert p._cost({}).amount_si == 0

    def test_cost_unknown_without_usage(self):
        cost = DeepSeekScript({})._cost(None)
        assert cost.is_known is False
        assert cost.source.value == "unknown"
        # 未知成本必须给区间，否则预算保护算不了
        assert cost.est_min_si == 0 and cost.est_max_si == to_si("1.0")
        assert cost.detail == {"note": "无 usage 返回"}

    def test_summarize_success_and_failure(self, monkeypatch):
        seen = []

        def fake_summarize(text):
            seen.append(text)
            return "摘要"

        monkeypatch.setattr(llm, "summarize", fake_summarize)
        assert DeepSeekScript({}).summarize("正文") == "摘要"
        assert seen == ["正文"]

        def boom(text):
            raise RuntimeError("llm down")

        monkeypatch.setattr(llm, "summarize", boom)
        assert DeepSeekScript({}).summarize("正文") == ""


# --------------------------------------------------------------------------- openai 兼容脚本
_SCRIPT_PROFILES = [
    (QwenScript, "DASHSCOPE_API_KEY", "https://dashscope.aliyuncs.com/compatible-mode/v1",
     "qwen-plus"),
    (KimiScript, "MOONSHOT_API_KEY", "https://api.moonshot.cn/v1", "moonshot-v1-32k"),
    (GlmScript, "ZHIPU_API_KEY", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"),
    (DoubaoScript, "ARK_API_KEY", "https://ark.cn-beijing.volces.com/api/v3",
     "doubao-pro-32k"),
    (SiliconFlowScript, "SILICONFLOW_API_KEY", "https://api.siliconflow.cn/v1",
     "Qwen/Qwen2.5-72B-Instruct"),
    (OpenAIScript, "OPENAI_API_KEY", "https://api.openai.com/v1", "gpt-4o-mini"),
]


class TestOpenAICompatScript:
    @pytest.mark.parametrize("cls,env_key,base,model", _SCRIPT_PROFILES)
    def test_profile_wiring(self, monkeypatch, cls, env_key, base, model):
        monkeypatch.setattr(config, env_key, "sk-test")
        monkeypatch.setattr(config, cls.profile["env_url"], "", raising=False)
        p = cls({})
        assert p.available() is True
        assert p._key() == "sk-test"
        assert p._base() == base
        assert p._model() == model
        assert p.cost_estimate() == to_si("0.5")

        # 环境变量里的 base_url 优先于内置默认
        monkeypatch.setattr(config, cls.profile["env_url"], "https://env.invalid/v1/",
                            raising=False)
        assert p._base() == "https://env.invalid/v1"
        # 实例 config 又优先于环境变量
        p2 = cls({"base_url": "https://inst.invalid/v1/", "model": "custom"})
        assert p2._base() == "https://inst.invalid/v1"
        assert p2._model() == "custom"

        monkeypatch.setattr(config, env_key, "")
        assert p.available() is False

    def test_ollama_no_key_and_tags_probe(self, monkeypatch):
        monkeypatch.setattr(config, "OLLAMA_BASE_URL", "")
        captured = {}

        def fake_urlopen(url, timeout=None):
            captured["url"] = url
            captured["timeout"] = timeout
            return _Resp({}, status=200)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = OllamaScript({})
        # 本地 Ollama 不校验 key，但 available() 必须真的去探活
        assert p._key() == "ollama"
        assert p.available() is True
        assert captured == {"url": "http://127.0.0.1:11434/api/tags", "timeout": 3}

        monkeypatch.setattr("urllib.request.urlopen",
                            lambda *a, **k: _Resp({}, status=500))
        assert p.available() is False
        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(OSError("refused")))
        assert p.available() is False
        assert p._cost({"prompt_tokens": 999}).amount_si == 0
        assert p._cost({"prompt_tokens": 999}).detail == {"note": "本地推理"}

    def test_chat_builds_request_and_parses_response(self, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-openai")
        monkeypatch.setattr(config, "OPENAI_BASE_URL", "")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["method"] = req.get_method()
            captured["ctype"] = req.get_header("Content-type")
            captured["auth"] = req.get_header("Authorization")
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return _Resp({
                "choices": [{"message": {"content": "模型回复"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            })

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        p = OpenAIScript({"base_url": "https://api.invalid/v1/"})
        text, usage = p._chat([{"role": "user", "content": "你好"}],
                              temperature=0.3, max_tokens=50)
        assert text == "模型回复"
        assert usage == {"prompt_tokens": 3, "completion_tokens": 4}
        assert captured["url"] == "https://api.invalid/v1/chat/completions"
        assert captured["method"] == "POST"
        assert captured["ctype"] == "application/json"
        assert captured["auth"] == "Bearer sk-openai"
        assert captured["timeout"] == 180
        assert captured["body"] == {
            "model": "gpt-4o-mini",
            "messages": [{"role": "user", "content": "你好"}],
            "temperature": 0.3,
            "max_tokens": 50,
            "response_format": {"type": "json_object"},
        }

    def test_chat_errors(self, monkeypatch):
        monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-openai")
        monkeypatch.setattr(config, "OPENAI_BASE_URL", "")
        p = OpenAIScript({"base_url": "https://api.invalid/v1"})

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(_http_error(429, "rate limited")))
        with pytest.raises(ProviderError) as ei:
            p._chat([{"role": "user", "content": "x"}])
        assert ei.value.provider == "openai" and ei.value.retryable is True
        assert "openai 返回 429" in str(ei.value) and "rate limited" in str(ei.value)

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("timed out")))
        with pytest.raises(ProviderError, match="openai 调用失败"):
            p._chat([{"role": "user", "content": "x"}])

        monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp(b"not json"))
        with pytest.raises(ProviderError, match="openai 调用失败"):
            p._chat([{"role": "user", "content": "x"}])

        # 200 但结构不对：报格式异常，而不是裸 KeyError
        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *a, **k: _Resp({"choices": []}))
        with pytest.raises(ProviderError, match="返回格式异常"):
            p._chat([{"role": "user", "content": "x"}])

    def test_cost(self):
        p = OpenAIScript({})
        assert p._cost(None).is_known is False
        assert p._cost({}).is_known is False
        cost = p._cost({"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000})
        # gpt-4o-mini 1 元/百万输入 + 3 元/百万输出
        assert cost.amount_si == 40_000
        assert cost.source.value == "api_return"
        assert cost.detail == {
            "prompt_tokens": 1_000_000, "completion_tokens": 1_000_000,
            "model": "gpt-4o-mini"}
        qwen = QwenScript({})
        assert qwen._cost({"prompt_tokens": 1_000_000}).amount_si == to_si("0.8")

    def test_generate_success_assembles_messages_and_indices(self, monkeypatch):
        p = OpenAIScript({})
        seen = []
        payload = {
            "chapter": 9,
            "summary": "s" * 300,
            "shots": [{"scene": "a"}, {"scene": "b", "index": 9}],
        }

        def fake_chat(messages, temperature=0.8, max_tokens=8000):
            seen.append(messages)
            return json.dumps(payload, ensure_ascii=False), {
                "prompt_tokens": 1_000_000, "completion_tokens": 0}

        monkeypatch.setattr(p, "_chat", fake_chat)
        res = p.generate("素材", None, 3, None)
        assert seen[0][0] == {"role": "system", "content": llm.SYSTEM_PROMPT}
        assert seen[0][1]["role"] == "user"
        # 没有 memory 就不该出现上下文段
        assert "【本章要求】第 3 章，拆成约 40 个镜头。" in seen[0][1]["content"]
        assert "【素材】素材" in seen[0][1]["content"]
        assert res.data["chapter"] == 9          # 模型给了就用模型的
        assert res.data["shots"][0]["index"] == 1
        assert res.data["shots"][1]["index"] == 9  # 模型给了 index 就不覆盖
        assert res.cost.amount_si == to_si("1.0")
        assert res.elapsed >= 0

    def test_generate_with_memory_context_and_writeback(self, monkeypatch):
        p = OpenAIScript({})
        mem = _Memory(context="前情提要")
        seen = []

        def fake_chat(messages, temperature=0.8, max_tokens=8000):
            seen.append(messages)
            return json.dumps({
                "summary": "总结" * 100,
                "shots": [{"scene": "a"}],
            }, ensure_ascii=False), {}

        monkeypatch.setattr(p, "_chat", fake_chat)
        res = p.generate("素材", mem, 4, 12)
        user = seen[0][1]["content"]
        assert user.startswith("前情提要")
        assert "第 4 章，拆成约 12 个镜头" in user
        assert ("context", "script") in mem.calls
        # 摘要进上下文只留前 200 字，写进滚动记忆只留前 120 字
        assert ("set_plot", {"chapter": 4, "progress": "总结" * 100}) in mem.calls
        assert ("add_summary", "第4章：" + "总结" * 60) in mem.calls
        assert res.cost.is_known is False  # usage 为空 -> 未知成本，不能记 0
        assert res.cost.source.value == "unknown"

    def test_generate_swallows_memory_failures(self, monkeypatch):
        p = OpenAIScript({})
        mem = _Memory(fail_context=True, fail_write=True)

        def fake_chat(messages, temperature=0.8, max_tokens=8000):
            return json.dumps({"shots": [{"scene": "a"}]}), {}

        monkeypatch.setattr(p, "_chat", fake_chat)
        res = p.generate("素材", mem, 1, 5)
        # 记忆读写失败不能拖垮本次生成
        assert res.data["shots"][0]["index"] == 1
        assert res.data["chapter"] == 1
        assert "前情提要" not in str(mem.calls)

    def test_generate_rejects_missing_shots_and_bad_json(self, monkeypatch):
        p = OpenAIScript({})
        monkeypatch.setattr(p, "_chat",
                            lambda *a, **k: (json.dumps({"summary": "x"}), {}))
        with pytest.raises(ProviderError, match="没有 shots"):
            p.generate("src", None, 1, 40)

        monkeypatch.setattr(p, "_chat", lambda *a, **k: ("完全不是 json", {}))
        # 模型没按 JSON 输出：插件必须抛 ProviderError，调用方才能按插件失败处理
        with pytest.raises(ProviderError, match="JSON"):
            p.generate("src", None, 1, 40)

    def test_summarize(self, monkeypatch):
        p = OpenAIScript({})
        seen = []

        def fake_chat(messages, temperature=0.8, max_tokens=8000):
            seen.append((messages, temperature, max_tokens))
            return "  摘要内容  ", {}

        monkeypatch.setattr(p, "_chat", fake_chat)
        assert p.summarize("正" * 5000) == "摘要内容"
        messages, temperature, max_tokens = seen[0]
        assert messages[0]["role"] == "user"
        assert messages[0]["content"].startswith("用 150 字总结这段剧情：\n")
        # 只送前 4000 字，避免本地小模型上下文爆掉
        assert len(messages[0]["content"]) == len("用 150 字总结这段剧情：\n") + 4000
        assert temperature == 0.3 and max_tokens == 600

        def boom(*a, **k):
            raise ProviderError("down", provider="openai")

        monkeypatch.setattr(p, "_chat", boom)
        assert p.summarize("正文") == ""


# --------------------------------------------------------------------------- 云端向量化
_EMBED_PROFILES = [
    (DoubaoEmbedding, "ARK_API_KEY", "https://ark.cn-beijing.volces.com/api/v3",
     "doubao-embedding-text-240715"),
    (QwenEmbedding, "DASHSCOPE_API_KEY",
     "https://dashscope.aliyuncs.com/compatible-mode/v1", "text-embedding-v3"),
    (SiliconFlowEmbedding, "SILICONFLOW_API_KEY", "https://api.siliconflow.cn/v1",
     "BAAI/bge-m3"),
    (OpenAIEmbedding, "OPENAI_API_KEY", "https://api.openai.com/v1",
     "text-embedding-3-small"),
]


def _fake_embed(captured, usage=None, reverse=False, rows=None):
    """统一的 /embeddings 替身：记录请求，并按 index 乱序返回。"""

    def fake_urlopen(req, timeout=None):
        body = json.loads(req.data.decode("utf-8"))
        captured.append({
            "url": req.full_url, "method": req.get_method(),
            "ctype": req.get_header("Content-type"),
            "auth": req.get_header("Authorization"),
            "body": body, "timeout": timeout,
        })
        src = rows
        if src is None:
            src = [{"index": i, "embedding": [float(i), 1.0]}
                   for i in range(len(body["input"]))]
        data = list(src)
        if reverse:
            data.reverse()
        return _Resp({"data": data, "usage": usage or {}})

    return fake_urlopen


class TestEmbeddingOpenAICompat:
    @pytest.mark.parametrize("cls,env_key,base,model", _EMBED_PROFILES)
    def test_profile_wiring(self, monkeypatch, cls, env_key, base, model):
        monkeypatch.setattr(config, env_key, "sk-test")
        monkeypatch.setattr(config, cls.profile["env_url"], "", raising=False)
        p = cls({})
        assert p.available() is True
        assert p._key() == "sk-test"
        assert p._base() == base
        assert p._model() == model
        assert p.cost_estimate().amount_si == 0

        monkeypatch.setattr(config, cls.profile["env_url"], "https://env.invalid/v1/",
                            raising=False)
        assert p._base() == "https://env.invalid/v1"
        p2 = cls({"base_url": "https://inst.invalid/v1/", "model": "custom"})
        assert p2._base() == "https://inst.invalid/v1" and p2._model() == "custom"

        monkeypatch.setattr(config, env_key, "")
        assert p.available() is False

    def test_embed_empty_does_not_call_http(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")

        def boom(*a, **k):
            raise AssertionError("空输入不应发请求")

        monkeypatch.setattr("urllib.request.urlopen", boom)
        res = DoubaoEmbedding({}).embed([])
        assert res.vectors == [] and res.dim == 0
        assert res.cost.amount_si == 0

    def test_embed_batches_sorts_and_accumulates_usage(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        monkeypatch.setattr(config, "ARK_BASE_URL", "")
        captured = []
        monkeypatch.setattr(
            "urllib.request.urlopen",
            _fake_embed(captured, usage={"total_tokens": 100}, reverse=True))
        p = DoubaoEmbedding({})
        texts = [i for i in range(12)]
        res = p.embed(texts)
        # max_batch=10：12 条拆成 10 + 2 两次请求
        assert len(captured) == 2
        assert len(captured[0]["body"]["input"]) == 10
        assert captured[1]["body"]["input"] == ["10", "11"]
        assert captured[0]["body"]["model"] == "doubao-embedding-text-240715"
        # 数字输入也要转成字符串，否则部分网关会 400
        assert captured[0]["body"]["input"][0] == "0"
        assert captured[0]["url"] == "https://ark.cn-beijing.volces.com/api/v3/embeddings"
        assert captured[0]["method"] == "POST"
        assert captured[0]["ctype"] == "application/json"
        assert captured[0]["auth"] == "Bearer sk-test"
        assert captured[0]["timeout"] == 60

        # 服务端乱序返回时按 index 还原，不能把顺序交给运气
        assert res.vectors == [[float(i), 1.0] for i in range(10)] + [[0.0, 1.0], [1.0, 1.0]]
        assert res.dim == 2
        # doubao 单价 0.5 元/百万 token，两次 usage 共 200 -> 1 丝
        assert res.cost.amount_si == 1
        assert res.cost.source.value == "unit_price"
        assert res.elapsed >= 0

    @pytest.mark.parametrize("cls,env_key,expected_si", [
        (DoubaoEmbedding, "ARK_API_KEY", 5_000),
        (QwenEmbedding, "DASHSCOPE_API_KEY", 5_000),
        (OpenAIEmbedding, "OPENAI_API_KEY", 1_500),
        (SiliconFlowEmbedding, "SILICONFLOW_API_KEY", 0),
    ])
    def test_embed_cost_from_prompt_tokens(self, monkeypatch, cls, env_key, expected_si):
        monkeypatch.setattr(config, env_key, "sk-test")
        captured = []
        monkeypatch.setattr(
            "urllib.request.urlopen",
            _fake_embed(captured, usage={"prompt_tokens": 1_000_000,
                                         "total_tokens": 7}))
        res = cls({}).embed(["a"])
        # prompt_tokens 优先于 total_tokens（后者常含缓存/额外计费口径）
        assert res.cost.amount_si == expected_si
        assert res.vectors == [[0.0, 1.0]]

    def test_embed_empty_response_and_missing_usage(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        captured = []
        monkeypatch.setattr("urllib.request.urlopen", _fake_embed(captured, rows=[]))
        res = DoubaoEmbedding({}).embed(["a"])
        assert res.vectors == [] and res.dim == 0
        assert res.cost.amount_si == 0

    def test_embed_http_and_transport_errors(self, monkeypatch):
        monkeypatch.setattr(config, "ARK_API_KEY", "sk-test")
        p = DoubaoEmbedding({})

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(_http_error(429, "rate limited")))
        with pytest.raises(ProviderError) as ei:
            p.embed(["a"])
        assert ei.value.provider == "doubao"
        assert "向量化返回 429" in str(ei.value) and "rate limited" in str(ei.value)

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("timed out")))
        with pytest.raises(ProviderError, match="向量化失败"):
            p.embed(["a"])

        monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp(b"not json"))
        with pytest.raises(ProviderError, match="向量化失败"):
            p.embed(["a"])


class TestMockEmbedding:
    def test_available_and_cost(self):
        p = MockEmbedding({})
        assert p.available() is True
        assert p.cost_estimate().amount_si == 0
        assert p.dim == 64 and p.max_batch == 100

    def test_embed_is_deterministic_and_normalized(self):
        p = MockEmbedding({})
        a = p.embed(["汉"])
        b = p.embed(["汉"])
        assert a.vectors == b.vectors
        assert a.dim == 64 and len(a.vectors[0]) == 64
        norm = sum(v * v for v in a.vectors[0]) ** 0.5
        assert norm == pytest.approx(1.0)
        # 单字只落在 md5 前 8 位对应的桶里，其它维必须为 0
        idx = int(hashlib.md5("汉".encode("utf-8")).hexdigest()[:8], 16) % 64
        assert a.vectors[0][idx] == pytest.approx(1.0)
        assert sum(1 for v in a.vectors[0] if v) == 1

    def test_embed_empty_and_non_string(self):
        p = MockEmbedding({})
        empty = p.embed([])
        assert empty.vectors == [] and empty.dim == 64
        res = p.embed(["ab", 12])
        assert len(res.vectors) == 2
        # 非字符串要先 str()，否则 for ch in t 会直接 TypeError
        assert res.vectors[1] == p.embed(["12"]).vectors[0]


# --------------------------------------------------------------------------- 视觉向量化
class TestVisionEmbedding:
    def test_image_to_data_url(self, tmp_path):
        png = tmp_path / "a.png"
        png.write_bytes(b"PNGDATA")
        assert image_to_data_url(png) == (
            "data:image/png;base64," + base64.b64encode(b"PNGDATA").decode("ascii"))
        jpg = tmp_path / "b.JPG"
        jpg.write_bytes(b"JPGDATA")
        assert image_to_data_url(str(jpg)).startswith("data:image/jpeg;base64,")
        # 未知后缀按 png 处理，总比发一个空 mime 好
        other = tmp_path / "c.gif"
        other.write_bytes(b"GIF")
        assert image_to_data_url(other).startswith("data:image/png;base64,")

    def test_image_to_data_url_missing_file(self, tmp_path):
        with pytest.raises(ProviderError) as ei:
            image_to_data_url(tmp_path / "nope.png")
        assert ei.value.retryable is False and "图片不存在" in str(ei.value)

    def test_init_available_and_cost(self, monkeypatch):
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "")
        monkeypatch.setattr(config, "VL_EMBED_MODEL", "cfg-model")
        monkeypatch.setattr(config, "SILICONFLOW_BASE_URL", "https://cfg.invalid/v1/")
        p = SiliconFlowVisionEmbedding({})
        assert p.available() is False
        assert p.model == "cfg-model"
        assert p.base == "https://cfg.invalid/v1"
        assert p.cost_estimate().amount_si == 0

        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sk-sf")
        p2 = SiliconFlowVisionEmbedding(
            {"model": "inst-model", "base_url": "https://inst.invalid/v1/"})
        assert p2.available() is True
        assert p2.model == "inst-model" and p2.base == "https://inst.invalid/v1"

    def test_embed_empty(self, monkeypatch):
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sk-sf")

        def boom(*a, **k):
            raise AssertionError("空输入不应发请求")

        monkeypatch.setattr("urllib.request.urlopen", boom)
        p = SiliconFlowVisionEmbedding({})
        res = p.embed([])
        assert res.vectors == [] and res.dim == 0
        assert p.embed_images([]).vectors == []
        assert p.embed_mixed([]).vectors == []

    def test_embed_text_one_request_per_item(self, monkeypatch):
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sk-sf")
        captured = []
        monkeypatch.setattr("urllib.request.urlopen", _fake_embed(captured, reverse=True))
        p = SiliconFlowVisionEmbedding({"base_url": "https://inst.invalid/v1/"})
        res = p.embed(["a", "b"])
        # 服务端对多图/多条支持不稳，客户端逐条请求
        assert len(captured) == 2
        assert captured[0]["body"] == {
            "model": p.model, "input": [{"text": "a"}], "encoding_format": "float"}
        assert captured[1]["body"]["input"] == [{"text": "b"}]
        assert captured[0]["url"] == "https://inst.invalid/v1/embeddings"
        assert captured[0]["auth"] == "Bearer sk-sf"
        assert captured[0]["timeout"] == 120
        assert res.vectors == [[0.0, 1.0], [0.0, 1.0]]
        assert res.dim == 2

    def test_embed_images_and_mixed(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sk-sf")
        a = tmp_path / "a.png"
        a.write_bytes(b"AAA")
        b = tmp_path / "b.jpg"
        b.write_bytes(b"BBB")
        captured = []
        monkeypatch.setattr("urllib.request.urlopen", _fake_embed(captured))
        p = SiliconFlowVisionEmbedding({})
        res = p.embed_images([a, b])
        assert len(captured) == 2
        assert captured[0]["body"]["input"][0]["image"].startswith("data:image/png;base64,")
        assert captured[1]["body"]["input"][0]["image"].startswith("data:image/jpeg;base64,")
        assert len(res.vectors) == 2

        captured.clear()
        p.embed_mixed([
            {"text": "hi"},
            {"image": str(a)},
            {"image": "data:image/png;base64,QUJD"},
        ])
        assert len(captured) == 3
        assert captured[0]["body"]["input"] == [{"text": "hi"}]
        assert captured[1]["body"]["input"][0]["image"].startswith("data:image/png;base64,")
        # 已经是 data URL 的不要二次编码
        assert captured[2]["body"]["input"] == [{"image": "data:image/png;base64,QUJD"}]

    def test_embed_images_missing_file_makes_no_request(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sk-sf")

        def boom(*a, **k):
            raise AssertionError("图片不存在时不应发请求")

        monkeypatch.setattr("urllib.request.urlopen", boom)
        p = SiliconFlowVisionEmbedding({})
        with pytest.raises(ProviderError, match="图片不存在"):
            p.embed_images([tmp_path / "missing.png"])

    def test_embed_sorts_rows_and_handles_empty_data(self, monkeypatch):
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sk-sf")
        rows = [{"index": 1, "embedding": [1.0]}, {"index": 0, "embedding": [0.0]}]
        captured = []
        monkeypatch.setattr("urllib.request.urlopen", _fake_embed(captured, rows=rows))
        p = SiliconFlowVisionEmbedding({})
        res = p.embed(["a"])
        assert res.vectors == [[0.0], [1.0]] and res.dim == 1

        captured.clear()
        monkeypatch.setattr(
            "urllib.request.urlopen", _fake_embed(captured, rows=[]))
        res2 = p.embed(["a"])
        assert res2.vectors == [] and res2.dim == 0

    def test_embed_errors(self, monkeypatch):
        monkeypatch.setattr(config, "SILICONFLOW_API_KEY", "sk-sf")
        p = SiliconFlowVisionEmbedding({})

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(_http_error(500, "server bad")))
        with pytest.raises(ProviderError) as ei:
            p.embed(["a"])
        assert ei.value.provider == "siliconflow_vl"
        assert "向量化返回 500" in str(ei.value) and "server bad" in str(ei.value)

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda *a, **k: (_ for _ in ()).throw(TimeoutError("timed out")))
        with pytest.raises(ProviderError, match="向量化失败"):
            p.embed(["a"])

        monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp(b"not json"))
        with pytest.raises(ProviderError, match="向量化失败"):
            p.embed(["a"])


# --------------------------------------------------------------------------- 本地向量模型
class _FakeSentenceTransformer:
    """假模型：只记录构造参数，不碰 torch / 网络。"""

    def __init__(self, name, cache_folder=None, local_files_only=None):
        self.name = name
        self.cache_folder = cache_folder
        self.local_files_only = local_files_only


def _fake_st_module(cls=_FakeSentenceTransformer):
    mod = types.ModuleType("sentence_transformers")
    mod.SentenceTransformer = cls
    return mod


class TestLocalSTEmbedding:
    def test_init_defaults_env_and_config(self, monkeypatch):
        monkeypatch.delenv("LOCAL_EMBED_MODEL", raising=False)
        monkeypatch.delenv("ST_CACHE_DIR", raising=False)
        p = LocalSTEmbedding({})
        assert p.model_name == "BAAI/bge-small-zh-v1.5"
        assert p.cache_dir == local_mod._DEFAULT_CACHE
        assert p._model is None
        # 默认缓存目录必须在仓库 models/ 下，不能跑到用户主目录
        assert Path(local_mod._DEFAULT_CACHE) == (
            Path(local_mod.__file__).resolve().parents[4] / "models")

        monkeypatch.setenv("LOCAL_EMBED_MODEL", "env-model")
        monkeypatch.setenv("ST_CACHE_DIR", "env-cache")
        assert LocalSTEmbedding({}).model_name == "env-model"
        assert LocalSTEmbedding({}).cache_dir == "env-cache"

        p2 = LocalSTEmbedding({"model": "cfg-model", "cache_dir": "cfg-cache"})
        assert p2.model_name == "cfg-model" and p2.cache_dir == "cfg-cache"
        assert p2.model_info() == {"model": "cfg-model", "cache_dir": "cfg-cache"}

    def test_cost_estimate_is_zero(self):
        assert LocalSTEmbedding({}).cost_estimate().amount_si == 0

    def test_available_true_and_false(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "sentence_transformers", _fake_st_module())
        assert LocalSTEmbedding({}).available() is True
        _block_import(monkeypatch, "sentence_transformers")
        assert LocalSTEmbedding({}).available() is False

    def test_load_lazy_offline_flags_and_cache(self, tmp_path, monkeypatch):
        calls = []

        class ST(_FakeSentenceTransformer):
            def __init__(self, name, cache_folder=None, local_files_only=None):
                super().__init__(name, cache_folder, local_files_only)
                calls.append((name, cache_folder, local_files_only))

        monkeypatch.setitem(sys.modules, "sentence_transformers", _fake_st_module(ST))
        for flag in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
                     "HF_HUB_DISABLE_SYMLINKS_WARNING"):
            monkeypatch.delenv(flag, raising=False)
        cache = tmp_path / "models"
        p = LocalSTEmbedding({"cache_dir": str(cache)})
        model = p._load()
        # 模型缓存后必须禁止联网检查更新，否则每次启动都卡在 HuggingFace
        assert calls == [("BAAI/bge-small-zh-v1.5", str(cache), True)]
        assert cache.exists()
        assert model is p._model
        assert p._load() is model and len(calls) == 1

    def test_load_import_error(self, tmp_path, monkeypatch):
        cache = tmp_path / "models"
        _block_import(monkeypatch, "sentence_transformers")
        p = LocalSTEmbedding({"cache_dir": str(cache)})
        with pytest.raises(ProviderError) as ei:
            p._load()
        assert ei.value.retryable is False
        assert "pip install sentence-transformers" in str(ei.value)

    def test_load_constructor_error(self, tmp_path, monkeypatch):
        cache = tmp_path / "models"

        class BrokenST:
            def __init__(self, *a, **k):
                raise RuntimeError("model not cached")

        monkeypatch.setitem(sys.modules, "sentence_transformers", _fake_st_module(BrokenST))
        p2 = LocalSTEmbedding({"cache_dir": str(cache)})
        with pytest.raises(ProviderError) as ei2:
            p2._load()
        assert "加载模型失败" in str(ei2.value)
        assert "model not cached" in str(ei2.value)
        assert p2._model is None

    def test_embed_empty_does_not_load(self, monkeypatch):
        p = LocalSTEmbedding({})
        monkeypatch.setattr(p, "_load", lambda: (_ for _ in ()).throw(
            AssertionError("空输入不应加载模型")))
        res = p.embed([])
        assert res.vectors == [] and res.dim == 0

    def test_embed_success_and_kwargs(self):
        seen = {}

        class Model:
            def encode(self, texts, **kwargs):
                seen["texts"] = texts
                seen["kwargs"] = kwargs
                return [[0.1, 0.2], [0.3, 0.4]]

        p = LocalSTEmbedding({})
        p._model = Model()
        res = p.embed(["a", 12])
        # 本地模型也必须走 str()，否则数字会让部分 tokenizer 报错
        assert seen["texts"] == ["a", "12"]
        assert seen["kwargs"] == {
            "batch_size": 32, "normalize_embeddings": True,
            "show_progress_bar": False, "convert_to_numpy": True}
        assert res.vectors == [[0.1, 0.2], [0.3, 0.4]]
        assert res.dim == 2
        assert res.cost.amount_si == 0
        assert res.elapsed >= 0

    def test_embed_loads_model_and_wraps_encode_error(self):
        class Model:
            def encode(self, texts, **kwargs):
                return [[1.0]]

        p = LocalSTEmbedding({})
        p._load = lambda: Model()
        assert p.embed(["a"]).dim == 1

        class Broken:
            def encode(self, texts, **kwargs):
                raise RuntimeError("encode failed")

        p2 = LocalSTEmbedding({})
        p2._load = lambda: Broken()
        with pytest.raises(ProviderError, match="编码失败"):
            p2.embed(["a"])
