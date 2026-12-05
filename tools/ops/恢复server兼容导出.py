# -*- coding: utf-8 -*-
"""恢复 server.py 的「兼容导出」块。

为什么会丢：
    重构后 server.py 只剩装配层，很多东西只是「为了向后兼容而导入」的，
    在自己文件里并不使用 → `ruff --fix` 把它们当未使用导入删掉了。
    但 tests 与外部脚本仍在读 server.X（conftest 还会 monkeypatch server.PROJECTS），
    删掉之后 26 个用例在 fixture 阶段就 AttributeError。

修法：
    不用 import（会被 ruff 判未使用），改成**显式赋值**：
        PROJECTS = projects_dir()
        EDITABLE = _h.EDITABLE
    ...
    赋值语句是「产生值的语句」，ruff 不会删；而且语义更清楚：
    这就是一组对外承诺的兼容名字。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SERVER = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")

COMPAT = '''
# ---------------------------------------------------------------- 兼容导出
# 重构（2026-12-05）后，很多名字已经搬到 web/paths.py、web/state.py、
# web/helpers.py、web/routers/。但 tests 与外部脚本仍按 `server.X`
# 访问它们（conftest 还会 monkeypatch server.PROJECTS 做数据隔离），
# 所以这里显式再导出一次。
#
# 为什么用赋值而不是 import：
#   单纯 import 进来的名字在本文件内没被使用，`ruff --fix` 会当
#   未使用导入删掉（这次就是这么丢的，26 个用例 fixture 直接报错）。
#   显式赋值是产生值的语句，ruff 不会动，也把「这是对外承诺的兼容接口」
#   这个意图写清楚了。
from . import helpers as _compat_helpers  # noqa: E402

PROJECTS = projects_dir()
MEM_SECTIONS = _compat_helpers.MEM_SECTIONS
EDITABLE = _compat_helpers.EDITABLE
KEY_STATUS = _compat_helpers.KEY_STATUS
_fmt_ts = _compat_helpers.fmt_ts
name_quote = _compat_helpers.name_quote
_guess_kind = _compat_helpers.guess_kind
_key_status = _compat_helpers.key_status
_build_preview = _compat_helpers.build_preview
_chapter_video = _compat_helpers.chapter_video
_read_json = _compat_helpers.read_json
'''


def main():
    t = SERVER.read_text(encoding="utf-8")
    if "兼容导出" in t:
        print("  已有兼容导出块，跳过")
        return 0

    anchor = "def serve(host=\"127.0.0.1\", port=8501):"
    if anchor not in t:
        raise SystemExit("找不到 serve()，结构可能变了")
    t = t.replace(anchor, COMPAT.strip("\n") + "\n\n\n" + anchor, 1)

    # 确保 projects_dir 已导入
    if "from .paths import projects_dir" not in t:
        t = t.replace("from .paths import proj_dir as _proj_dir",
                      "from .paths import projects_dir\nfrom .paths import proj_dir as _proj_dir", 1)
    SERVER.write_text(t, encoding="utf-8")
    print("  ✅ 已加兼容导出块")
    print("  server.py 现在 %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
