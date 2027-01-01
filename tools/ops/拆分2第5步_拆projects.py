# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 5 步：projects.py（530 行 / 14 路由）→ projects / chapters。

为什么按「函数名」而不是按 URL 前缀：
    这两组路由的 URL 都以 /api/projects 开头，前缀区分不了。
    真正不同的是「操作对象」：
        项目级   列表 / 详情 / 删除 / 重命名 / 导出信息        → projects.py
        单集级   单集详情 / 删集 / 重做 / 上传 / 日志 / 剧本 / 审计 → chapters.py

为什么不继续拆 usage_db.py（885 行）：
    它的状态（_DB_PATH / _CONN / _QUEUE）被测试用 monkeypatch 直接打在
    模块属性上；拆成包之后，patch 打在包上不会影响子模块里的引用，
    要么改一堆测试，要么加一层间接层 —— 收益（更小的文件）远小于风险。
    这一点写进 docs/重构计划.md 的「为什么不拆」里。
"""
import ast
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 拆分工具2 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_split2")
SRC = R / "src/manju/web/routers"

PROJECT_FUNCS = {"list_projects", "project_detail", "delete_project",
                 "rename_project", "export_project_info"}
# 其余都算单集级（chapter_* / retry_failed / upload_manual / stage_*）

HEAD_CHAPTERS = '''# -*- coding: utf-8 -*-
"""单集路由（拆分自 projects.py，2026-12-06）。

所有以「项目 + 集数」为操作对象的接口：单集详情、删集、重做失败镜头、
上传人工素材、日志、剧本读写与继承、质量审计。

为什么和项目级分开：
    项目级操作一天几次（建/删/改名），单集级操作一天几十次（看进度、重跑）；
    改动频率和 review 关注点完全不同，混在一个文件里容易误碰。
"""
from fastapi import APIRouter, Body, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ... import config
from ..helpers import chapter_video as _chapter_video
from ..helpers import fmt_ts as _fmt_ts
from ..helpers import name_quote  # noqa: F401
from ..helpers import read_json as _read_json
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir
from ..state import manager

router = APIRouter()

'''


def main():
    src = SRC / "projects.py"
    t = src.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    # 用 ast 找每条路由对应的函数名
    tree = ast.parse(t)
    lines = t.split("\n")
    project_spans, chapter_spans = [], []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        is_route = any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                       and d.func.attr in ("get", "post", "put", "delete", "patch")
                       for d in node.decorator_list)
        if not is_route:
            continue
        start = min(d.lineno for d in node.decorator_list) - 1
        block = "\n".join(lines[start:node.end_lineno])
        if node.name in PROJECT_FUNCS:
            project_spans.append((node.name, start, node.end_lineno, block))
        else:
            chapter_spans.append((node.name, start, node.end_lineno, block))

    print("  项目级: %d 个 → %s" % (len(project_spans), [x[0] for x in project_spans]))
    print("  单集级: %d 个 → %s" % (len(chapter_spans), [x[0] for x in chapter_spans]))

    # 从后往前删单集级，剩下的就是项目级
    out = list(lines)
    for _n, s, e, _b in sorted(chapter_spans, key=lambda x: -x[1]):
        del out[s:e]
    rest = re.sub(r"\n{4,}", "\n\n\n", "\n".join(out))
    src.write_text(rest, encoding="utf-8")
    print("  ✅ projects.py: %d → %d 行" % (orig, len(rest.split("\n"))))

    body = "\n\n".join(T.fix_rel_imports(b) for _n, _s, _e, b in chapter_spans)
    p = SRC / "chapters.py"
    p.write_text(HEAD_CHAPTERS + body + "\n", encoding="utf-8")
    print("  ✅ chapters.py: %d 行" % len(p.read_text(encoding="utf-8").split("\n")))

    # 注册
    sp = R / "src/manju/web/server.py"
    st = sp.read_text(encoding="utf-8")
    anchor = "app.include_router(projects_router)\n"
    if "chapters_router" not in st:
        st = st.replace(anchor, anchor
                        + "\n# ---- 路由：单集\n"
                        + "from .routers.chapters import router as chapters_router  # noqa: E402\n"
                        + "app.include_router(chapters_router)\n", 1)
        sp.write_text(st, encoding="utf-8")
        print("  ✅ server.py 注册 chapters router")
    return 0


if __name__ == "__main__":
    sys.exit(main())
