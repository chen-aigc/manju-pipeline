# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 7b 步（续 2）：把 MEM_SECTIONS / EDITABLE / KEY_STATUS 常量真正搬到 helpers.py。

上一支脚本的 grab_const 有 bug：它把「注释 + 定义」写成两份，
实际只把注释留在了 helpers.py，定义还留在 server.py，导致 import 失败。
这次用「按行号整段复制 + 整段删除」的笨办法，写完立即回读校验。

三个常量：
    MEM_SECTIONS  记忆分区（memory 路由用）
    EDITABLE      设置白名单（settings 用）—— 能在线改的配置项
    KEY_STATUS    密钥状态表（settings 用）—— 只显示「有没有填」，不返回值
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
HELPERS = R / "src/manju/web/helpers.py"

NAMES = ["MEM_SECTIONS", "EDITABLE", "KEY_STATUS"]


def extract_block(lines, name):
    """按行号找出「[注释块] + 名字 = ...(括号配平)」，返回 (start, end)。

    返回的下标是 0-based、end 不含（切片风格）。
    """
    start = None
    for i, l in enumerate(lines):
        if l.startswith(name + " =") or l.startswith(name + "="):
            start = i
            break
    if start is None:
        return None
    # 往上吃注释行（只吃紧邻的）
    while start > 0 and lines[start - 1].lstrip().startswith("#"):
        start -= 1
    # 往下按括号配平
    depth = 0
    for i in range(start, len(lines)):
        depth += lines[i].count("(") + lines[i].count("[") + lines[i].count("{")
        depth -= lines[i].count(")") + lines[i].count("]") + lines[i].count("}")
        if depth <= 0:
            return start, i + 1
    return None


def main():
    st = SERVER.read_text(encoding="utf-8")
    lines = st.split("\n")
    blocks = []
    spans = []

    for name in NAMES:
        span = extract_block(lines, name)
        if not span:
            print("  ⚠️ server.py 里找不到 %s（可能已搬走）" % name)
            continue
        s, e = span
        blocks.append("\n".join(lines[s:e]))
        spans.append((s, e))
        print("  ✅ 切出 %-14s 第 %d-%d 行（%d 行）" % (name, s + 1, e, e - s))

    if not blocks:
        print("  没有可搬的常量")
        return 0

    # 从后往前删，避免行号漂移
    for s, e in sorted(spans, reverse=True):
        del lines[s:e]
    SERVER.write_text("\n".join(lines), encoding="utf-8")

    # 追加到 helpers.py（先清掉上次留下的孤立注释）
    ht = HELPERS.read_text(encoding="utf-8").rstrip("\n")
    ht += ("\n\n# ---------------------------------------------------------------- 常量\n"
           "from pathlib import Path as _Path  # noqa: F401  常量里可能用到 Path\n\n"
           + "\n\n".join(blocks) + "\n")
    HELPERS.write_text(ht, encoding="utf-8")

    # 回读校验
    h = HELPERS.read_text(encoding="utf-8")
    ok = all(("%s = " % n) in h or ("%s =" % n) in h for n in NAMES)
    print()
    print("  回读 helpers.py: %s（%d 行）"
          % ("✅ 三个常量都在" if ok else "❌ 仍缺", len(h.split("\n"))))
    s2 = SERVER.read_text(encoding="utf-8")
    left = [n for n in NAMES if ("%s = " % n) in s2 or ("%s =" % n) in s2]
    print("  server.py 残留: %s（%d 行）"
          % (left if left else "无", len(s2.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
