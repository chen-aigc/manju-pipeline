# -*- coding: utf-8 -*-
"""embedding 插件：本地模型（sentence-transformers）。

为什么优先本地：
    · 零成本——推理在自己机器上跑，不消耗任何 API 额度
    · 隐私——剧本和图片不出本机
    · 稳定——不受任何服务商余额/限流影响
    · 离线可用

代价：
    · 首次要下载模型（100MB 左右，之后缓存在本地）
    · 装依赖占空间（torch 约 2GB）
    · 首次加载模型约 3-5 秒

模型选择：
    bge-small-zh-v1.5   ~100MB，512 维，中文，CPU 上每条约 20ms
    这是「一个项目几万条摘要」场景下的最佳性价比点。
    换成 bge-base/m3 精度略高，但内存和速度成本翻倍以上。

⚠️ 首次调用会触发模型下载，需要联网。之后完全离线。
"""
import os
import time

from ..base import ProviderError
from ..registry import register
from .base import EmbeddingProvider, EmbeddingResult
from ...core.cost import Cost

# 模型缓存目录默认放在项目根目录下 models/
# __file__ = <root>/src/manju/plugins/embedding/local.py
# dirname ×5 = <root>
_DEFAULT_CACHE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))), "models")


class LocalSTEmbedding(EmbeddingProvider):
    """sentence-transformers 本地模型。"""

    name = "local"
    max_batch = 32

    def __init__(self, conf=None):
        super().__init__(conf)
        self.model_name = (self.config.get("model")
                           or os.environ.get("LOCAL_EMBED_MODEL")
                           or "BAAI/bge-small-zh-v1.5")
        self.cache_dir = (self.config.get("cache_dir")
                          or os.environ.get("ST_CACHE_DIR")
                          or _DEFAULT_CACHE)
        self._model = None

    # ---------------- 基础 ----------------
    def available(self):
        try:
            import sentence_transformers  # noqa: F401
            return True
        except ImportError:
            return False

    def cost_estimate(self):
        return Cost.zero()

    def _load(self):
        """惰性加载模型（第一次调用才下载/加载）。"""
        if self._model is not None:
            return self._model

        # 模型一旦缓存到本地，就不要再联网检查更新。
        # 不设这个的话，每次启动都会去 huggingface.co 拉一遍
        # additional_chat_templates，网络不好时重试 5 次、每次最多 8 秒，
        # 直接把出图流程卡死。
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ProviderError(
                "本地向量模型需要 sentence-transformers：\n"
                "  pip install sentence-transformers",
                provider=self.name, retryable=False) from exc

        os.makedirs(self.cache_dir, exist_ok=True)
        try:
            self._model = SentenceTransformer(
                self.model_name,
                cache_folder=self.cache_dir,
                local_files_only=True)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(
                f"{self.name} 加载模型失败（模型未缓存？首次运行需联网下载一次）：{exc}",
                provider=self.name) from exc
        return self._model

    # ---------------- 接口 ----------------
    def embed(self, texts):
        if not texts:
            return EmbeddingResult(vectors=[], dim=0)

        t0 = time.time()
        model = self._load()
        texts = [str(t) for t in texts]

        try:
            arr = model.encode(
                texts,
                batch_size=int(self.max_batch),
                normalize_embeddings=True,   # 归一化后余弦=点积
                show_progress_bar=False,
                convert_to_numpy=True)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(
                f"{self.name} 编码失败：{exc}",
                provider=self.name) from exc

        vectors = [list(map(float, row)) for row in arr]
        return EmbeddingResult(
            vectors=vectors,
            dim=len(vectors[0]) if vectors else 0,
            cost=Cost.zero(),
            elapsed=time.time() - t0)

    def model_info(self):
        return {"model": self.model_name, "cache_dir": self.cache_dir}


@register("embedding", "local")
class _Reg(LocalSTEmbedding):
    pass
