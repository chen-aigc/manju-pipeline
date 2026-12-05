# -*- coding: utf-8 -*-
"""共享路径与安全函数（从 web/server.py 抽出）。

为什么抽：
    重构的第一步是「把路由搬出去」，但路由依赖 PROJECTS / 安全路径校验。
    如果各 router 反向 `from ..server import PROJECTS`，会形成循环导入
    （server 要 import routers，routers 又要 import server）。
    所以先把这两样搬到独立模块，server.py 继续 import 它们 —— 行为零变化。

约定：
    · 这里只放「无副作用、无全局可变状态」的东西
    · 有缓存/单例语义的（THUMB_CACHE、limiter 等）留在各自模块里
"""
from pathlib import Path

from fastapi import HTTPException

from .. import config

# 项目根目录（所有章节数据的父目录）
PROJECTS = Path(config.PROJECTS_DIR)

# 前端静态资源目录
STATIC_DIR = Path(__file__).parent / "static"


def safe_rel(path: str) -> Path:
    """把相对路径解析成 PROJECTS 下的绝对路径，并挡住越界访问。

    为什么必须挡：路径参数是用户可控的，`../../etc/passwd` 这类输入
    如果不拦，等于把整台机器的文件读权限给出去了。
    实现上用 resolve() + parents 判断，比字符串黑名单可靠
    （绕过手法如 URL 编码、`..%2f`、Windows 8.3 短名都过不了 resolve）。
    """
    p = (PROJECTS / path).resolve()
    if PROJECTS.resolve() not in p.parents and p != PROJECTS.resolve():
        raise HTTPException(403, "越界路径")
    return p


# 兼容旧名字：server.py 里原来叫 _safe_rel
_safe_rel = safe_rel
