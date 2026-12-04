# -*- coding: utf-8 -*-
"""把 tools/pre_push.sh 安装成 git pre-push 钩子。

为什么用「模板文件 + 复制」而不是把脚本内容写在 Python 字符串里：
    sh 脚本里有 $、反斜杠、中文路径，写在 Python 字符串里要处理多层转义，
    第一次就是这么写出问题的（路径变成 \\D:\\...、变量被吃掉）。
    改成「模板文件 + shutil.copy」之后没有转义问题。

用法：
    python tools/ops/安装pre-push钩子.py
跳过钩子：
    git push --no-verify
"""
import os
import shutil
import stat
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "tools" / "pre_push.sh"
DST = ROOT / ".git" / "hooks" / "pre-push"


def main():
    if not (ROOT / ".git").exists():
        print("  ❌ 不是 git 仓库: %s" % ROOT)
        return 1
    if not SRC.exists():
        print("  ❌ 找不到模板: %s" % SRC)
        return 1

    DST.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC, DST)
    # 统一 LF（Windows 上复制可能是 CRLF，sh 会报 bad interpreter）
    text = DST.read_text(encoding="utf-8")
    DST.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")

    try:
        mode = os.stat(DST).st_mode
        os.chmod(DST, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except Exception:  # noqa: BLE001
        pass

    print("  ✅ 已安装: %s" % DST)
    print("     模板来源: %s" % SRC.relative_to(ROOT))
    print("     跳过方式: git push --no-verify")
    return 0


if __name__ == "__main__":
    sys.exit(main())
