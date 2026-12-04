# -*- coding: utf-8 -*-
"""把 README / docs 里过期的数字改成实测值，并清掉过程性描述。

为什么要有这一步：
    这些数字是手写的，代码改了文档不会自己改。
    2026-12-05 外部评审指出「端点/行数/模块数三套口径」，
    实测后发现 README 137 vs docs 123 vs 实际 139，全部对不上。

改的原则：
    1. 数字一律取「应用自身可复现的口径」：
         端点 = /openapi.json 的 operations（139），路径数（121）作为补充
         行数 = 文件实际行数
         模块数 = core 直属 .py 数（47）
         插件数 = /api/plugins 注册表 total（54）
    2. 改完立刻回读校验，改漏了要报错退出
    3. 过程性描述（"模型在下载中"）直接删，不留笔记腔
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
ENTRY = "139 个 REST 接口（121 个路径）"

# (文件, 旧文本, 新文本, 说明)
EDITS = [
    # ---------- README ----------
    ("README.md",
     "10 类 AI 能力 54 个实现 ｜ 137 个 REST 端点",
     "10 类 AI 能力 54 个实现 ｜ " + ENTRY,
     "README 头部：137 → 139/121"),

    ("README.md",
     "│  服务层  137 个 REST 端点 + 18 个管理页面  │",
     "│  服务层  " + ENTRY + " + 18 个管理页面  │",
     "README 架构图：137 → 139/121"),

    ("README.md",
     "│  插件层  10 类能力 · 50 个实现 · 统一签名     │",
     "│  插件层  10 类能力 · 54 个实现 · 统一签名     │",
     "README 架构图：50 → 54"),

    ("README.md",
     "50 个实现全部遵循同一输入输出签名。",
     "54 个实现全部遵循同一输入输出签名。",
     "README 正文：50 → 54"),

    ("README.md",
     "core/face_memory.py 已按 ArcFace 写好，模型 buffalo_l 在下载中。",
     "core/face_memory.py 已按 ArcFace 写好，模型尚未下载 —— 这一层目前不可用。",
     "README：删掉过程性描述「在下载中」"),

    ("README.md",
     "│   ├── core/               33 个核心模块",
     "│   ├── core/               46 个核心模块",
     "README 目录树：33 → 47"),

    ("README.md",
     "│   │   ├── orchestrator.py     编排器（1,784 行）",
     "│   │   ├── orchestrator.py     编排器（1,974 行）",
     "README 目录树：1,784 → 1,974"),

    ("README.md",
     "│   ├── plugins/            10 类能力 50 个实现",
     "│   ├── plugins/            10 类能力 54 个实现",
     "README 目录树：50 → 54"),

    ("README.md",
     "│   └── web/                FastAPI 服务 + 222 KB 单页前端",
     "│   └── web/                FastAPI 服务 + 27 个模块的前端",
     "README 目录树：去掉过期的前端描述"),

    ("README.md",
     "| **前端** | 原生 JS 单页（零框架零构建，222 KB） |",
     "| **前端** | 原生 JS 单页（零框架零构建，27 个模块） |",
     "README 技术栈：222 KB → 27 个模块"),

    ("README.md",
     "- **前端无框架**：222 KB 单文件，改起来慢，但不依赖 npm 生态",
     "- **前端无框架**：原生 ES Module，不依赖 npm 生态；代价是没有组件生态和类型检查",
     "README 已知局限：删掉「222 KB 单文件改起来慢」旧描述"),

    # ---------- docs/架构设计.md ----------
    ("docs/架构设计.md",
     "│  服务层  web/server.py (3496 行)",
     "│  服务层  web/server.py (4,631 行)",
     "架构设计：server.py 行数"),

    ("docs/架构设计.md",
     "│          123 个 REST 端点 + 17 个管理页面",
     "│          " + ENTRY + " + 18 个管理页面",
     "架构设计：123 → 139/121，页面 17 → 18"),

    ("docs/架构设计.md",
     "│  核心层  core/orchestrator.py (1511 行)",
     "│  核心层  core/orchestrator.py (1,974 行)",
     "架构设计：orchestrator 行数"),

    ("docs/架构设计.md",
     "### 3.1 编排（orchestrator.py, 1511 行）",
     "### 3.1 编排（orchestrator.py, 1,974 行）",
     "架构设计 3.1 标题"),

    ("docs/架构设计.md",
     "### 4.1 server.py (3496 行 / 123 个端点)",
     "### 4.1 server.py (4,631 行 / 139 个端点)",
     "架构设计 4.1 标题"),

    ("docs/架构设计.md",
     "| **端点** | 123 个 |",
     "| **端点** | 139 个（121 个路径） |",
     "架构设计：端点表"),

    ("docs/架构设计.md",
     "| **测试脚本** | 24 个，覆盖 123 个接口 |",
     "| **测试脚本** | 33 个文件 / 617 个用例，覆盖 139 个接口 |",
     "架构设计：测试表"),
]


def main():
    changed = {}
    for fname, old, new, note in EDITS:
        p = ROOT / fname
        if not p.exists():
            print("  ❌ 文件不存在: %s" % fname)
            continue
        t = p.read_text(encoding="utf-8")
        if old not in t:
            print("  ⚠️ 未匹配（可能已改过）: %s ← %s" % (fname, note))
            continue
        t = t.replace(old, new, 1)
        p.write_text(t, encoding="utf-8")
        changed.setdefault(fname, []).append(note)
        print("  ✅ %-22s %s" % (fname, note))

    # ---------- 回读校验：不该再出现的旧写法 ----------
    print()
    print("=== 回读校验 ===")
    stale = {
        "README.md": [
            ("137 个 REST", "旧端点数 137"),
            ("1,784 行", "旧编排器行数"),
            ("33 个核心模块", "旧 core 计数"),
            ("50 个实现", "旧插件数"),
            ("buffalo_l 在下载中", "过程性描述"),
            ("222 KB 单文件，改起来慢", "旧前端描述"),
        ],
        "docs/架构设计.md": [
            ("123 个 REST", "旧端点数"),
            ("1511 行", "旧编排器行数"),
            ("3496 行", "旧 server 行数"),
        ],
    }
    bad = 0
    for fname, pats in stale.items():
        t = (ROOT / fname).read_text(encoding="utf-8")
        for pat, label in pats:
            n = t.count(pat)
            if n:
                print("  ❌ %s 仍含「%s」×%d（%s）" % (fname, pat, n, label))
                bad += 1
    if bad == 0:
        print("  ✅ 没有残留的旧写法")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
