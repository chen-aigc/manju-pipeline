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

def projects_dir() -> Path:
    """项目根目录（每次现取 config）。

    为什么是函数不是常量：
        tests/conftest.py 用 monkeypatch 改 config.PROJECTS_DIR 做数据隔离；
        如果这里 import 时就绑死，monkeypatch 对路由不生效 ——
        测试的数据隔离会失效（真的发生过：数据写进真实 projects/）。
    """
    return Path(config.PROJECTS_DIR)


def __getattr__(name):
    """兼容老写法 paths.PROJECTS（现算，不返回快照）。"""
    if name == "PROJECTS":
        return projects_dir()
    raise AttributeError(name)

# 前端静态资源目录
STATIC_DIR = Path(__file__).parent / "static"


def safe_rel(path: str) -> Path:
    """把相对路径解析成 PROJECTS 下的绝对路径，并挡住越界访问。

    为什么必须挡：路径参数是用户可控的，`../../etc/passwd` 这类输入
    如果不拦，等于把整台机器的文件读权限给出去了。
    实现上用 resolve() + parents 判断，比字符串黑名单可靠
    （绕过手法如 URL 编码、`..%2f`、Windows 8.3 短名都过不了 resolve）。
    """
    p = (projects_dir() / path).resolve()
    if projects_dir().resolve() not in p.parents and p != projects_dir().resolve():
        raise HTTPException(403, "越界路径")
    return p


# 兼容旧名字：server.py 里原来叫 _safe_rel
_safe_rel = safe_rel

# ---------------------------------------------------------------- 项目路径
# 从 server.py 搬来（第 5 步）：30+ 个路由共用，放这里避免各 router 重复实现。
# ---------------------------------------------------------------- 工具
def proj_dir(name):
    p = projects_dir() / name
    if not p.exists():
        raise HTTPException(404, f"项目不存在：{name}")
    return p

def chapter_dir(name, chapter):
    try:
        num = int(chapter)
    except (TypeError, ValueError):
        raise HTTPException(404, f"不是有效的集数：{chapter}")
    d = proj_dir(name) / (f"chapter_{num:03d}")
    if not d.exists():
        raise HTTPException(404, f"第 {chapter} 集不存在")
    return d

# 兼容旧名字（server.py 与部分脚本还在用带下划线的）
_proj_dir = proj_dir
_chapter_dir = chapter_dir
