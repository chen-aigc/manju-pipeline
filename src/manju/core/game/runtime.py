# -*- coding: utf-8 -*-
"""兼容层：狼人杀专用的 ActionCache / Trajectory，底层已统一到 core.runtime。

为什么保留这个文件：
    game/engine.py 与 game/cli.py 直接用「prompt 字符串」当缓存 key，
    而且轨迹日志用 **kwargs 的松散写法。直接改成通用 Cache/Trace 会动到
    正在跑的对局逻辑；这里做一个薄适配层，语义不变、实现共享，
    以后要统一也只改一处。

    ActionCache.get(prompt) / put(prompt, response, tokens)  → 内部按 prompt 指纹存
    Trajectory.log(**kw)                                     → 内部包成 trace 事件
"""
import hashlib

from ..taskflow.cache import Cache
from ..taskflow.trace import Trace


def prompt_hash(prompt: str) -> str:
    """prompt 的短指纹（与历史缓存文件保持同一口径，不能换成通用 fingerprint）。"""
    return hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:20]


class ActionCache:
    """按 prompt 内容缓存模型返回（幂等重放的核心）。"""

    def __init__(self, path):
        self._cache = Cache(path)

    @property
    def hits(self) -> int:
        return self._cache.hits

    @property
    def misses(self) -> int:
        return self._cache.misses

    def get(self, prompt: str):
        return self._cache.get(prompt_hash(prompt))

    def put(self, prompt: str, response: str, tokens: int = 0):
        self._cache.put(prompt_hash(prompt), response, tokens)

    def stats(self):
        return self._cache.stats()

    def close(self):
        self._cache.close()


class Trajectory:
    """决策轨迹：每次 _ask 记一行（是否命中缓存、是否重试、有无结果）。"""

    def __init__(self, path=None):
        self._trace = Trace(path)

    def log(self, **kw):
        event = kw.pop("event", "decision")
        return self._trace.log(event, **kw)

    def summary(self):
        """保持旧字段名（狼人杀统计脚本用）：steps / cache_hits / llm_calls / retries / empty。"""
        steps = [r for r in self._trace.rows if r.get("event") == "decision"]
        out = {"steps": len(steps), "cache_hits": 0, "llm_calls": 0,
               "retries": 0, "empty": 0}
        for r in steps:
            if r.get("cache_hit"):
                out["cache_hits"] += 1
            else:
                out["llm_calls"] += 1
            if r.get("retry"):
                out["retries"] += 1
            if not r.get("ok", True):
                out["empty"] += 1
        return out

    def close(self):
        self._trace.close()
