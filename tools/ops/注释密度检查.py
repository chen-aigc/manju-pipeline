# -*- coding: utf-8 -*-
"""注释密度检查：今天动过的文件里，注释够不够。

为什么看这个：
    这个项目的注释风格是「解释为什么，不解释是什么」。
    但今天赶夜工写的代码（MySQL 镜像、各种运维脚本）容易只顾跑通，
    所以单独量一遍：每个文件的注释行占比、有没有函数 docstring。

判定口径：
    注释行 = 以 # 开头的行 + 三引号 docstring 内的行
    好     ≥ 12% 且 函数 docstring 覆盖率 ≥ 60%
    一般   8% ~ 12%
    偏少   < 8%
"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")

# 今天动过/新建的文件
TARGETS = [
    "src/manju/core/usage_db.py",
    "src/manju/config.py",
    "src/manju/web/routers/system.py",
    "src/manju/web/paths.py",
    "src/manju/web/state.py",
    "src/manju/web/deps.py",
    "src/manju/web/helpers.py",
    "src/manju/web/server.py",
    "src/manju/web/routers/media.py",
    "src/manju/web/routers/auth.py",
    "src/manju/web/routers/ledger.py",
    "src/manju/web/routers/versions.py",
    "src/manju/web/routers/jobs.py",
    "src/manju/web/routers/projects.py",
    "src/manju/web/routers/assets.py",
    "src/manju/web/routers/history.py",
    "src/manju/web/routers/memory.py",
    "src/manju/web/routers/misc.py",
    "tests/test_usage_mysql.py",
    "tests/conftest.py",
]


def analyze(path: Path):
    t = path.read_text(encoding="utf-8")
    lines = t.split("\n")
    total = len([l for l in lines if l.strip()])

    # docstring 行号集合
    doc_lines = set()
    try:
        tree = ast.parse(t)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                for ln in range(body[0].lineno, (body[0].end_lineno or body[0].lineno) + 1):
                    doc_lines.add(ln)

    comment = sum(1 for i, l in enumerate(lines, 1)
                  if l.strip().startswith("#") or i in doc_lines)

    funcs = [n for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    with_doc = 0
    for f in funcs:
        if f.body and isinstance(f.body[0], ast.Expr) \
                and isinstance(f.body[0].value, ast.Constant) \
                and isinstance(f.body[0].value.value, str):
            with_doc += 1

    ratio = comment / total * 100 if total else 0
    cover = with_doc / len(funcs) * 100 if funcs else 100
    return dict(total=total, comment=comment, ratio=ratio,
                funcs=len(funcs), with_doc=with_doc, cover=cover)


def main():
    print()
    print("  %-42s %6s %6s %7s %8s" % ("文件", "有效行", "注释行", "注释率", "docstring"))
    print("  " + "-" * 76)
    weak = []
    for rel in TARGETS:
        p = R / rel
        if not p.exists():
            continue
        r = analyze(p)
        if not r:
            continue
        flag = ""
        if r["ratio"] < 8 or r["cover"] < 60:
            flag = " ← 偏少"
            weak.append(rel)
        print("  %-42s %6d %6d %6.1f%% %8s%s"
              % (rel.replace("src/manju/", ""), r["total"], r["comment"],
                 r["ratio"], "%d/%d" % (r["with_doc"], r["funcs"]), flag))
    print()
    if weak:
        print("  需要补注释: %s" % ", ".join(weak))
    else:
        print("  ✅ 全部达标（≥8% 注释 且 docstring ≥60%）")
    return 0 if not weak else 1


if __name__ == "__main__":
    sys.exit(main())
