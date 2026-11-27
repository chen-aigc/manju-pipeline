# -*- coding: utf-8 -*-
"""embedding 插件：图片/多模态向量化（硅基流动 Qwen3-VL）。

用途：
    视觉特征记忆层的核心——给每张生成图算一个语义向量，
    和角色定妆照的基准向量比对，量化「这一镜还是不是这个人」。

相比纯像素指纹（consistency.py 里的 aHash）的区别：
    aHash 比的是「整体亮暗结构」——换个人但构图一样的图也能过
    VL embedding 比的是「画面语义」——能识别「这不是同一个角色」

⚠️ 一次请求最多传 1 张图：实测服务端对多图批次支持不稳，
   批量时在客户端循环。
"""
import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from ..base import ProviderError
from ..registry import register
from .base import EmbeddingProvider, EmbeddingResult
from ... import config
from ...core.cost import Cost


_MIME = {".png": "image/png", ".jpg": "image/jpeg",
         ".jpeg": "image/jpeg", ".webp": "image/webp"}


def image_to_data_url(path):
    """把图片读成 data URL（base64 内联，不走图床）。"""
    p = Path(path)
    if not p.exists():
        raise ProviderError(f"图片不存在：{p}", retryable=False)
    mime = _MIME.get(p.suffix.lower(), "image/png")
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


class SiliconFlowVisionEmbedding(EmbeddingProvider):
    """硅基流动 Qwen3-VL-Embedding：文本和图片到同一向量空间。

    同时支持：
        · embed_text(texts)       → 文本向量
        · embed_images(paths)     → 图片向量
        · embed_mixed(parts)      → 混合（图文对齐）
    """

    name = "siliconflow_vl"
    max_batch = 1

    def __init__(self, conf=None):
        super().__init__(conf)
        self.model = (self.config.get("model")
                      or getattr(config, "VL_EMBED_MODEL",
                                 "Qwen/Qwen3-VL-Embedding-8B"))
        self.base = (self.config.get("base_url")
                     or getattr(config, "SILICONFLOW_BASE_URL",
                                "https://api.siliconflow.cn/v1")).rstrip("/")
        self.key = getattr(config, "SILICONFLOW_API_KEY", "") or ""

    def available(self):
        return bool(self.key)

    def cost_estimate(self):
        return Cost.zero()

    # ---------------- 接口 ----------------
    def embed(self, texts):
        """基类要求的文本向量（和角色图片向量不在同一空间，仅备用）。"""
        items = [{"text": str(t)} for t in (texts or [])]
        return self._embed_items(items)

    def embed_images(self, paths):
        """图片 → 向量。"""
        items = [{"image": image_to_data_url(p)} for p in (paths or [])]
        return self._embed_items(items)

    def embed_mixed(self, parts):
        """混合输入，parts 元素形如
           {"text": "..."} / {"image": "/path/a.png"}"""
        items = []
        for it in parts or []:
            if "image" in it and not str(it["image"]).startswith("data:"):
                items.append({"image": image_to_data_url(it["image"])})
            else:
                items.append(dict(it))
        return self._embed_items(items)

    # ---------------- 调用 ----------------
    def _embed_items(self, items):
        if not items:
            return EmbeddingResult(vectors=[], dim=0)

        out = []
        total_tokens = 0
        t0 = time.time()

        for it in items:
            body = json.dumps({
                "model": self.model,
                "input": [it],
                "encoding_format": "float",
            }, ensure_ascii=False).encode("utf-8")

            req = urllib.request.Request(
                self.base + "/embeddings", data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            req.add_header("Authorization", "Bearer " + self.key)

            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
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

            rows = data.get("data") or []
            rows.sort(key=lambda x: x.get("index", 0))
            for r in rows:
                out.append(list(r.get("embedding") or []))

            usage = data.get("usage") or {}
            total_tokens += int(usage.get("total_tokens") or 0)

        return EmbeddingResult(vectors=out,
                               dim=len(out[0]) if out else 0,
                               cost=Cost.zero(),
                               elapsed=time.time() - t0)


@register("embedding", "siliconflow_vl")
class _Reg(SiliconFlowVisionEmbedding):
    pass
