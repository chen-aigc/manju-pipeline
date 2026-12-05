# -*- coding: utf-8 -*-
"""进程级的共享单例（从 web/server.py 抽出）。

为什么需要它：
    路由拆到 routers/ 之后，多个模块都要用同一个 JobManager。
    如果各模块各自 `JobManager(PROJECTS)`，会变成多个实例 ——
    任务提交在一个实例里、查询在另一个实例里，表现就是「提交了查不到」。
    所以单例必须只有一处创建。

放什么：
    · 有状态、必须唯一的对象（JobManager）

不放什么：
    · 无状态的常量/函数 → 放 paths.py
    · 纯路由相关的缓存（如缩略图）→ 留在对应 router 里
"""
from .jobs import JobManager
from .paths import PROJECTS

# 全局唯一的任务管理器（提交 / 查询 / 取消都走它）
manager = JobManager(PROJECTS)
