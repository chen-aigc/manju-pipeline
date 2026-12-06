# -*- coding: utf-8 -*-
"""管线编排（对外 API 与拆分前一致：Orchestrator / JobResult / STAGES 等）。

内部按阶段拆成 6 个 mixin 文件；实例属性共享，
所以拆开只是方法换了文件，运行行为完全不变。
"""
from .base import (STAGES, JobResult, OrchestratorBase,  # noqa: F401
                   _normalize, _suggest, _video_prompt_for)
from .stages_script import StagesScriptMixin
from .stages_image import StagesImageMixin
from .stages_media import StagesMediaMixin
from .stages_edit import StagesEditMixin
from .extras import ExtrasMixin


class Orchestrator(OrchestratorBase, StagesScriptMixin, StagesImageMixin, StagesMediaMixin, StagesEditMixin, ExtrasMixin):
    """按 STAGES 顺序跑各阶段；阶段实现分布在 mixin 里。"""


__all__ = ["Orchestrator", "JobResult", "STAGES"]
