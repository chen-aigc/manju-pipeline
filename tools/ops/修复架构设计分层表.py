# -*- coding: utf-8 -*-
"""修 docs/架构设计.md：把被误替换的「三层职责表」恢复，并把分组表放到正确位置。

事故经过（要记下来）：
    上一支脚本用正则找「**分组：**」那张旧表（合计 99，与 139 对不上），
    想把它换成实测值。但正则里的 `(?:\\|.*\\n)+` 一路吃到了文档更靠前的
    三层职责表，结果把「插件层/核心层/服务层」三行替换掉了，
    还在表头后面粘了一行标题 —— 文档结构被破坏。

修法：
    1) 按原文恢复三层职责表（内容来自 git HEAD）
    2) 只针对第 4.1 节里真正的「**分组：**」块做替换（先定位该字符串，
       再取其后的表格行，不跨段）
"""
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
DOC = R / "docs" / "架构设计.md"

LAYER_TABLE = """| 层 | 唯一职责 | 换层的代价 |
|---|---|---|
| **插件层** | 把外部能力（模型/工具）包装成统一接口 | 换供应商只需加一个文件 |
| **核心层** | 决定"什么时候做什么、失败了怎么办" | 换业务逻辑不动插件 |
| **服务层** | 把人（Web）和机器（CLI）接到核心层 | 换 UI 不动核心 |"""

GROUP_ROWS = [
    ("项目与单集", 14, "`/api/projects/*`"),
    ("任务与进度", 11, "`/api/jobs/*`、`/api/progress`"),
    ("素材与人工", 13, "`/api/assets/*`、`/api/manual/*`"),
    ("版本与快照", 12, "`/api/versions/*`、`/api/snapshots/*`"),
    ("回滚与回收站", 11, "`/api/rollback/*`、`/api/trash/*`"),
    ("审核与体检", 5, "`/api/review/*`、`/api/statecheck/*`"),
    ("安全", 12, "`/api/auth/*`、`/api/users/*`"),
    ("账本与告警", 15, "`/api/spend`、`/api/usage/*`、`/api/alerts/*`"),
    ("扩展（3D/电台/批量/确认）", 14, "`/api/3d/*`、`/api/radio/*`"),
    ("系统", 7, "`/api/health`、`/api/settings`"),
    ("其他", 25, "`/api/style`、`/api/export`、`/media` 等"),
]


def main():
    t = DOC.read_text(encoding="utf-8")
    lines = t.split("\n")

    # ---------- 1) 恢复三层表 ----------
    # 找到被弄坏的表头行（含「**按业务域分组」）
    bad_idx = next((i for i, l in enumerate(lines)
                    if l.startswith("| 层 | 唯一职责 | 换层的代价 |")), None)
    if bad_idx is None:
        print("  ⚠️ 找不到残缺的三层表头")
    else:
        # 删除从表头开始、到「**反例**」之前的所有插入内容，
        # 再放回正确的三层表
        end = next((i for i in range(bad_idx, len(lines))
                    if lines[i].startswith("**反例**")), None)
        if end is None:
            print("  ⚠️ 找不到「**反例**」锚点")
        else:
            lines = lines[:bad_idx] + LAYER_TABLE.split("\n") + lines[end:]
            print("  ✅ 三层职责表已恢复（第 %d-%d 行）"
                  % (bad_idx + 1, bad_idx + len(LAYER_TABLE.split("\n"))))
    t = "\n".join(lines)

    # ---------- 2) 定位 4.1 节里的「**分组：**」块，替换其表格 ----------
    pos = t.find("**分组：**")
    if pos < 0:
        print("  ⚠️ 第 4.1 节的「**分组：**」已不存在")
    else:
        # 从「**分组：**」往后找第一张表的结尾（连续以 | 开头的行）
        seg = t[pos:]
        seg_lines = seg.split("\n")
        # seg_lines[0] = **分组：**
        i = 0
        while i < len(seg_lines) and not seg_lines[i].startswith("|"):
            i += 1
        j = i
        while j < len(seg_lines) and seg_lines[j].startswith("|"):
            j += 1

        table = "\n".join("| %s | %d | %s |" % r for r in GROUP_ROWS)
        new_seg = ("**按业务域分组（数自 openapi，合计 139 个操作）：**\n\n"
                   "| 组 | 端点数 | 代表 |\n|---|---|---|\n" + table + "\n")
        new_seg += "\n".join(seg_lines[j:])
        t = t[:pos] + new_seg
        print("  ✅ 4.1 节分组表已换成实测值")

    DOC.write_text(t, encoding="utf-8")

    # ---------- 3) 回读校验 ----------
    print()
    h = DOC.read_text(encoding="utf-8")
    checks = {
        "三层表完整（插件层/核心层/服务层）": all(k in h for k in ("**插件层**", "**核心层**", "**服务层**")),
        "表头没有粘连标题": "|---|---|**按业务域分组" not in h,
        "分组表合计 139": "合计 139 个操作" in h,
        "分组表在 4.1 节内": h.find("按业务域分组") > h.find("## 四、服务层"),
        "routers 模块表存在": "routers/misc.py" in h,
    }
    for k, v in checks.items():
        print("  %s %s" % ("✅" if v else "❌", k))
    return 0


if __name__ == "__main__":
    sys.exit(main())
