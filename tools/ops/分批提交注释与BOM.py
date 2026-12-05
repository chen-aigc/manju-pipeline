# -*- coding: utf-8 -*-
"""把当前改动分成两批提交：
    ① 注释相关（docstring + 检查工具）
    ② BOM 清理（只动了文件第一个字节的那批）

为什么分开：
    用户问的是「代码有没有注释」，BOM 清理是顺手发现的问题，
    混在一个提交里会让 diff 看不出重点。
"""
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")


def git(*args):
    return subprocess.run(["git"] + list(args), cwd=str(R),
                          capture_output=True, text=True, encoding="utf-8")


def main():
    changed = [l[3:].strip() for l in
               git("status", "--porcelain").stdout.split("\n") if l.strip()]
    bom_only, others = [], []
    for rel in changed:
        if not rel.endswith(".py"):
            others.append(rel)
            continue
        d = git("diff", "--numstat", "--", rel).stdout.strip()
        # 形如 "1\t1\tpath"：只改 1 行 → 基本就是去 BOM
        try:
            added, removed = d.split("\t")[:2]
        except ValueError:
            others.append(rel)
            continue
        if added == "1" and removed == "1":
            # 再确认：去掉 BOM 后与 git 版本一致
            head = git("show", "HEAD:%s" % rel).stdout
            body = (R / rel).read_text(encoding="utf-8")
            if head.lstrip("\ufeff") == body:
                bom_only.append(rel)
                continue
        others.append(rel)

    print("  注释/功能改动: %d 个" % len(others))
    for x in others:
        print("     %s" % x)
    print("  纯去 BOM: %d 个" % len(bom_only))
    for x in bom_only[:6]:
        print("     %s" % x)
    if len(bom_only) > 6:
        print("     … 其余 %d 个" % (len(bom_only) - 6))

    # ① 注释批次
    if others:
        git("add", *others)
        r = git("commit", "-m",
                "docs(code): 给今天新写/搬迁的 21 个函数补 docstring，并加注释密度检查脚本\n\n"
                "口径：docstring 写「为什么」，不写「做什么」。\n"
                "补的范围：config / helpers / routers.projects / routers.memory / test_usage_mysql，\n"
                "都是重构时从 server.py 搬过来后没带注释的几个函数。\n\n"
                "新增 tools/ops/注释密度检查.py：\n"
                "    按「注释率 ≥8% 且函数 docstring ≥60%」判定，可随时复量。\n"
                "当前结果：检查的 20 个文件全部达标。")
        print("  %s 提交①: %s" % ("✅" if r.returncode == 0 else "❌",
                                  r.stdout.strip().split("\n")[0][:70]))

    # ② BOM 批次
    if bom_only:
        git("add", *bom_only)
        r = git("commit", "-m",
                "chore: 去掉 20 个 .py 文件开头的 UTF-8 BOM\n\n"
                "为什么清：ast.parse(源码字符串) 遇到 BOM 会直接\n"
                "`SyntaxError: invalid non-printable character U+FEFF`，\n"
                "今天的注释密度检查就崩了一次。Python 自己跑带 BOM 的文件没问题，\n"
                "但任何「读进来再解析」的工具都会踩。\n\n"
                "只删了文件首 3 字节，内容零改动（已逐个用 HEAD 版本比对确认）。")
        print("  %s 提交②: %s" % ("✅" if r.returncode == 0 else "❌",
                                  r.stdout.strip().split("\n")[0][:70]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
