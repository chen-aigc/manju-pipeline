# -*- coding: utf-8 -*-
"""清理 BOM + 给两个运维脚本补 main() docstring。

为什么清 BOM：
    ast.parse(源码字符串) 遇到 UTF-8 BOM 会报
    `SyntaxError: invalid non-printable character U+FEFF`。
    Python 自己能跑带 BOM 的文件，但任何「读进来再解析」的工具都会踩到
    （今天的注释密度检查就崩了一次）。
    这个仓库的 .py 一直是无 BOM 的，保持一致。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
BOM = b"\xef\xbb\xbf"


def strip_boms():
    n = 0
    for p in R.rglob("*.py"):
        if ".venv" in str(p) or "node_modules" in str(p):
            continue
        b = p.read_bytes()
        if b.startswith(BOM):
            p.write_bytes(b[3:])
            n += 1
            print("  ✅ 去掉 BOM: %s" % p.relative_to(R))
    if not n:
        print("  没有带 BOM 的 .py 文件")
    return n


DOCS = {
    "tools/ops/补docstring.py": (
        "按「为什么」的口径给缺失的 docstring 补上，用 ast 定位插入点。"
    ),
    "tools/ops/MySQL设密码走共享内存.py": (
        "走 --skip-grant-tables + --shared-memory 给 root/manju 设密码，"
        "并补建 root@127.0.0.1（原来只有 localhost，TCP 连不上）。"
    ),
}


def add_main_docs():
    import ast
    for rel, doc in DOCS.items():
        p = R / rel
        if not p.exists():
            continue
        src = p.read_text(encoding="utf-8")
        tree = ast.parse(src)
        target = None
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "main":
                if isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                    target = None
                    break
                target = node
                break
        if not target:
            print("  - %s 已有 docstring 或没有 main" % rel)
            continue
        lines = src.split("\n")
        indent = " " * (target.body[0].col_offset)
        at = target.body[0].lineno - 1
        lines[at:at] = ['%s"""%s"""' % (indent, doc)]
        p.write_text("\n".join(lines), encoding="utf-8")
        ast.parse(p.read_text(encoding="utf-8"))
        print("  ✅ %s 补 main() docstring" % rel)


def main():
    strip_boms()
    print()
    add_main_docs()
    return 0


if __name__ == "__main__":
    sys.exit(main())
