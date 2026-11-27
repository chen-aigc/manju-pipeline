# -*- coding: utf-8 -*-
"""文本向量化接口。

用途：
    1. 语义去重——判断两条摘要是不是在说同一件事
    2. 语义检索——镜 20 生成时，从前面所有镜的描述里
       找出和它最相关的几条，而不是只有"最近 5 条"

为什么单独开一类插件：
    向量化不是一个"生成"环节，它不产出素材，
    而是给记忆层提供索引能力。塞进 script 插件会让接口变形。
"""
from abc import abstractmethod
from dataclasses import dataclass, field

from ...core.cost import Cost
from ..base import BaseProvider


@dataclass
class EmbeddingResult:
    vectors: list = field(default_factory=list)   # [[float, ...], ...]
    dim: int = 0
    cost: Cost = field(default_factory=Cost.zero)
    elapsed: float = 0.0


class EmbeddingProvider(BaseProvider):
    """文本向量化。"""

    # 单次请求最多几条文本
    max_batch = 10

    @abstractmethod
    def embed(self, texts):
        """把一批文本转成向量。

        Args:
            texts: List[str]

        Returns:
            EmbeddingResult，vectors 长度必须和 texts 一致
        """
        raise NotImplementedError
