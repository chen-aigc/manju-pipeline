# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""收尾修：把常量搬完 + 修 router 里的导入层级 + 补 KEY_STATUS。

现在的问题（上几支脚本留下的）：
    1. helpers.py 里 MEM_SECTIONS / EDITABLE 已经在了，
       但 KEY_STATUS 的正文没跟过来（只搬走了注释行）。
    2. server.py 里仍留着 KEY_STATUS 的定义（重复）。
    3. misc.py 里 `from .deps import ...` 层级错了（应为 `..deps`）。

做法：
    · KEY_STATUS 从 server.py 整段搬到 helpers.py（按行区间，含定义）
    · 修 misc.py 的导入层级
    · 删掉 helpers.py 里重复的「常量」分隔注释
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
HELPERS = R / "src/manju/web/helpers.py"
MISC = R / "src/manju/web/routers/misc.py"


def main():
    # ---------- 1) KEY_STATUS 整段搬 ----------
    st = SERVER.read_text(encoding="utf-8").split("\n")
    start = next(i for i, l in enumerate(st) if l.startswith("KEY_STATUS"))
    # 往下配平括号
    depth = 0
    end = start
    for i in range(start, len(st)):
        depth += st[i].count("(") - st[i].count(")")
        if depth <= 0:
            end = i + 1
            break
    block = "\n".join(st[start:end])
    del st[start:end]

    # 上面紧邻的注释（前端只读展示…）也一起搬
    note_start = start
    while note_start > 0 and st[note_start - 1].lstrip().startswith("#"):
        note_start -= 1
    note = "\n".join(st[note_start:start])
    del st[note_start:start]

    SERVER.write_text("\n".join(st), encoding="utf-8")
    print("  ✅ server.py 切出 KEY_STATUS（%d 行）" % len(block.split("\n")))

    ht = HELPERS.read_text(encoding="utf-8").rstrip("\n")
    if "KEY_STATUS = (" not in ht:
        ht += "\n\n" + (note + "\n" if note else "") + block + "\n"
        HELPERS.write_text(ht, encoding="utf-8")
        print("  ✅ helpers.py 写入 KEY_STATUS")
    else:
        print("  helpers.py 已有 KEY_STATUS")

    # 去掉重复的「常量」分隔注释
    h2 = HELPERS.read_text(encoding="utf-8")
    h2 = re.sub(r"(\n# -{10,} 常量\n)(?=\n*# -{10,} 常量\n)", "\n", h2)
    h2 = re.sub(r"\n\n\n\n+", "\n\n\n", h2)
    HELPERS.write_text(h2, encoding="utf-8")

    # ---------- 2) misc.py 导入层级 ----------
    mt = MISC.read_text(encoding="utf-8")
    before = mt.count("from .deps import")
    mt = mt.replace("from .deps import", "from ..deps import")
    # 顺便把 Path 导入整理到标准位置
    mt = mt.replace("from ..paths import projects_dir, safe_rel\nfrom pathlib import Path",
                    "from pathlib import Path\n\nfrom ..paths import projects_dir, safe_rel")
    MISC.write_text(mt, encoding="utf-8")
    print("  ✅ misc.py 修导入层级（%d 处 .deps → ..deps）" % before)

    # ---------- 3) 校验 ----------
    print()
    h = HELPERS.read_text(encoding="utf-8")
    for n in ["MEM_SECTIONS", "EDITABLE", "KEY_STATUS"]:
        print("  helpers.py %-14s %s" % (n, "✅" if (n + " = ") in h or (n + " =") in h else "❌"))
    s = SERVER.read_text(encoding="utf-8")
    print("  server.py 行数: %d" % len(s.split("\n")))
    for n in ["MEM_SECTIONS", "EDITABLE", "KEY_STATUS"]:
        left = [i + 1 for i, l in enumerate(s.split("\n")) if l.startswith(n + " =")]
        if left:
            print("  ⚠️ server.py 仍有 %s（行 %s）" % (n, left))
    return 0


if __name__ == "__main__":
    sys.exit(main())
