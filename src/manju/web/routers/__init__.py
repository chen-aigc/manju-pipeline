# -*- coding: utf-8 -*-
"""路由模块包。

拆分目标（见 docs/重构计划.md）：
    server.py 只留 app 装配（FastAPI 实例、中间件、include_router），
    业务路由按 URL 前缀拆到这里的各模块。

当前进度：
    ✅ media.py    首页 / 缩略图 / 媒体文件（3 个 GET）
"""
