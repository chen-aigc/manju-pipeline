# -*- coding: utf-8 -*-
"""embedding 插件：OpenAI 兼容的 /embeddings 接口。

同一个类，注册成多家：
    doubao   火山方舟（doubao-embedding）
    qwen     通义千问（DashScope 兼容模式）
    openai   OpenAI
    siliconflow 硅基流动

⚠️ 调用的是 {base_url}/embeddings，不是 /chat/completions。
   火山的 /api/v3 后面必须补 /embeddings，
   这是方舟接口和聊天接口唯一的路径差异。
"""
import json
import time
import urllib.error
import urllib.request

from ..base import ProviderError
from ..registry import register
from .base import EmbeddingProvider, EmbeddingResult
from ... import config
from ...core.cost import Cost


class OpenAICompatEmbedding(EmbeddingProvider):
    """通用 OpenAI 兼容向量化接口。"""

    profile = {
        "env_key": "OPENAI_API_KEY",
        "env_url": "OPENAI_BASE_URL",
        "base_url": "https://api.openai.com/v1",
        "model": "text-embedding-3-small",
        "price": 0.0,           # 元/百万 token（不确定就填 0，只记 token 数）
    }

    max_batch = 10

    # ---------------- 基础 ----------------
    def _key(self):
        return getattr(config, self.profile["env_key"], "") or ""

    def _base(self):
        return (self.config.get("base_url")
                or getattr(config, self.profile.get("env_url", ""), "")
                or self.profile["base_url"]).rstrip("/")

    def _model(self):
        return self.config.get("model") or self.profile["model"]

    def available(self):
        return bool(self._key())

    def cost_estimate(self):
        # 向量化很便宜，估值为 0，实际按 token 记账
        return Cost.zero()

    # ---------------- 调用 ----------------
    def embed(self, texts):
        if not texts:
            return EmbeddingResult(vectors=[], dim=0)

        texts = [str(t) for t in texts]
        out = []
        total_tokens = 0
        t0 = time.time()

        # 分批：单次请求条数有上限
        for i in range(0, len(texts), self.max_batch):
            chunk = texts[i:i + self.max_batch]
            payload = {
                "model": self._model(),
                "input": chunk,
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                self._base() + "/embeddings", data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            req.add_header("Authorization", "Bearer " + self._key())

            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read().decode("utf-8", "replace"))
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300]
                raise ProviderError(
                    f"{self.name} 向量化返回 {exc.code}：{detail}",
                    provider=self.name) from exc
            except Exception as exc:  # noqa: BLE001
                raise ProviderError(
                    f"{self.name} 向量化失败：{exc}",
                    provider=self.name) from exc

            items = data.get("data") or []
            # 按 index 排序，防止服务端乱序返回
            items.sort(key=lambda x: x.get("index", 0))
            for it in items:
                out.append(list(it.get("embedding") or []))

            usage = data.get("usage") or {}
            total_tokens += int(usage.get("prompt_tokens")
                                or usage.get("total_tokens") or 0)

        dim = len(out[0]) if out else 0
        price = float(self.profile.get("price") or 0)
        cost = Cost.from_price(price, total_tokens / 1_000_000.0)

        return EmbeddingResult(vectors=out, dim=dim, cost=cost,
                               elapsed=time.time() - t0)


@register("embedding", "doubao")
class DoubaoEmbedding(OpenAICompatEmbedding):
    """火山方舟 doubao-embedding。

    base_url 用 https://ark.cn-beijing.volces.com/api/v3
    代码会自动拼 /embeddings。
    """
    name = "doubao"
    profile = {
        "env_key": "ARK_API_KEY",
        "env_url": "ARK_BASE_URL",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "model": "doubao-embedding-text-240715",
        "price": 0.5,
    }


@register("embedding", "qwen")
class QwenEmbedding(OpenAICompatEmbedding):
    """通义千问 text-embedding-v3（DashScope 兼容模式）。"""
    name = "qwen"
    profile = {
        "env_key": "DASHSCOPE_API_KEY",
        "env_url": "DASHSCOPE_BASE_URL",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "text-embedding-v3",
        "price": 0.5,
    }


@register("embedding", "siliconflow")
class SiliconFlowEmbedding(OpenAICompatEmbedding):
    """硅基流动 BAAI/bge-m3（免费额度，中文效果好）。

    环境变量：
        SILICONFLOW_API_KEY
        SILICONFLOW_BASE_URL（可选，默认官方地址）

    bge-m3 的特点：
        · 中文语义强，一集剧本的摘要检索足够
        · 1024 维，比 OpenAI small 的 1536 维省存储
        · 免费额度够一个项目跑很久
    """
    name = "siliconflow"
    profile = {
        "env_key": "SILICONFLOW_API_KEY",
        "env_url": "SILICONFLOW_BASE_URL",
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "BAAI/bge-m3",
        "price": 0.0,
    }


@register("embedding", "openai")
class OpenAIEmbedding(OpenAICompatEmbedding):
    name = "openai"
    profile = {
        "env_key": "OPENAI_API_KEY",
        "env_url": "OPENAI_BASE_URL",
        "base_url": "https://api.openai.com/v1",
        "model": "text-embedding-3-small",
        "price": 0.15,
    }


@register("embedding", "mock")
class MockEmbedding(EmbeddingProvider):
    """零成本向量化：字符哈希散到固定维度。

    用途：没有 API Key 时跑通流程和测试。
    语义质量约等于随机，不要用在真实项目里。
    """
    name = "mock"
    max_batch = 100
    dim = 64

    def available(self):
        return True

    def cost_estimate(self):
        return Cost.zero()

    def embed(self, texts):
        import hashlib
        out = []
        for t in texts or []:
            vec = [0.0] * self.dim
            for ch in str(t):
                h = int(hashlib.md5(ch.encode("utf-8")).hexdigest()[:8], 16)
                vec[h % self.dim] += 1.0
            # 归一化
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            out.append([v / norm for v in vec])
        return EmbeddingResult(vectors=out, dim=self.dim)
