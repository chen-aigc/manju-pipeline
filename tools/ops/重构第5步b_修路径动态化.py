# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""把 web/paths.py 的 PROJECTS 从「模块级常量」改成「每次现取 config」。

为什么必须改（第 5 步踩到的坑）：
    tests/conftest.py 用 monkeypatch 把 config.PROJECTS_DIR 指到临时目录，
    但 paths.PROJECTS 是 import 时就算好的常量 —— monkeypatch 对常量无效。
    结果：拆到 routers/ 之后，凡是用 PROJECTS 的路由都指向真实目录，
    测试里全部 404 / 500（15 个用例挂掉）。

    修法：暴露 projects_dir() 函数，内部现读 config；
    safe_rel / proj_dir / chapter_dir 全部改用它。
    老代码写 paths.PROJECTS 的，用模块 __getattr__ 兜底（现算，不是快照）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web\paths.py")

OLD_CONST = '''# 项目根目录（所有章节数据的父目录）
PROJECTS = Path(config.PROJECTS_DIR)'''

NEW_FUNC = '''def projects_dir() -> Path:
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
    raise AttributeError(name)'''


def main():
    t = P.read_text(encoding="utf-8")
    if "def projects_dir()" in t:
        print("  已改过，跳过")
        return 0

    assert OLD_CONST in t, "paths.py 里没找到旧常量定义"
    t = t.replace(OLD_CONST, NEW_FUNC)

    # 三个函数改成动态取
    t = t.replace("p = (PROJECTS / path).resolve()",
                  "p = (projects_dir() / path).resolve()")
    t = t.replace(
        "if PROJECTS.resolve() not in p.parents and p != PROJECTS.resolve():",
        "if projects_dir().resolve() not in p.parents and p != projects_dir().resolve():")
    t = t.replace("p = PROJECTS / name", "p = projects_dir() / name")
    t = t.replace('d = _proj_dir(name) / (f"chapter_{num:03d}")',
                  'd = proj_dir(name) / (f"chapter_{num:03d}")')

    P.write_text(t, encoding="utf-8")
    print("  ✅ paths.py 已改：projects_dir() + __getattr__ 兼容")
    print()
    print("  关键行：")
    for line in t.split("\n"):
        s = line.strip()
        if any(k in s for k in ("projects_dir", "PROJECTS", "def proj_dir",
                                "def chapter_dir", "def safe_rel")):
            print("     %s" % s[:100])
    return 0


if __name__ == "__main__":
    sys.exit(main())
