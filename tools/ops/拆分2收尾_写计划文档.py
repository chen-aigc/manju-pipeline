# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""收尾：把「第二轮拆分」写进 docs/重构计划.md（已完成 / 不拆的理由）。

为什么写：
    两年后看到「orchestrator 包」的人会问「为什么拆 / 为什么 usage_db 没拆」。
    把判断写下来，比让下一个人重新评估一遍强。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_split2")
DOC = R / "docs/重构计划.md"

SECTION = """
---

## 第二轮拆分（2026-12-06）：单文件 → 包，全部在副本里做

第一轮把 `server.py` 拆成 `routers/` 之后，还有几个「单文件过长」的地方。
这一轮按同样的纪律处理：**先复制一份仓库，在副本里拆，每步跑同一套门禁**。

### 拆了什么

| 拆前 | 拆后 | 手法 |
|---|---|---|
| `routers/misc.py` 978 行 / 35 路由 | `system_ops.py` + `extensions.py` + `workflow.py` | 按 URL 前缀分组 |
| `routers/assets.py` 650 行 / 13 路由 | `assets.py` + `manual.py` + `pack.py` | 按业务域分组 |
| `projects.py` 530 行 / 14 路由 | `projects.py` + `chapters.py` | 按操作对象（项目 / 单集） |
| `image_gen.py` 1,822 行 | `image_gen/` 包 6 个模块 | 按依赖分层（素材表 → 零件 → 拼装 → 客户端 → 质检 → 编排） |
| `orchestrator.py` 1,974 行 | `orchestrator/` 包 6 个 mixin | 按管线阶段拆，`self.xxx` 不改 |

### 为什么不继续拆

| 文件 | 行数 | 不拆的理由 |
|---|---|---|
| `core/usage_db.py` | 885 | 它的状态（`_DB_PATH` / `_CONN` / `_QUEUE`）被测试用 monkeypatch 直接打在模块属性上；拆成包后 patch 打在包上不影响子模块引用，要么改一堆测试、要么加间接层。收益（文件更小）远小于风险 |
| `web/jobs.py`（管理端） | 511 | 一个类围绕一个队列，职责单一；拆开会把「任务生命周期」切碎 |
| `web/server.py` | 606 | 现在只剩装配 + 兼容导出；再拆就是拆 `include_router` 列表 |
| `web/static/legacy/index.html` | 6,113 | 旧版兜底页面，故意保留；拆它没有维护收益 |
| `image_gen/prompts_build.py` | 574 | 里面是那个 476 行的 `build_prompts`。按「角色+场景+光线+风格+材质」顺序拼，拆开会更难读，而且没有自然边界 |

### 这一轮踩的坑（都已修，且写进工具/测试）

1. **按前缀切路由时行号漂移**：先删 A 模块区间会让 B 模块行号偏移，
   把文件切成语法碎片。修法：所有区间合起来全局倒序删。
2. **正则改相对导入丢名字**：`from .. import atomic, integrity, lock, state`
   被改成只剩 `atomic`，运行时报 NameError。修法：整块 import 原样复制，
   只把点数 +1，多余导入交给 ruff 清理。
3. **`@staticmethod` 装饰器丢失**：提取方法时从 `def` 行起算，漏了上一行装饰器，
   `_safe_name() takes 1 positional argument but 2 were given`。
4. **测试 patch 目标失效**：拆分后 `generate_one` 用的是
   `image_gen/generate.py` 里导入的名字，patch 打在包（`image_gen.apply_prompt`）上无效，
   要打在归属模块上。
5. **文档校验口径失效**：orchestrator 变包后「单文件行数」没有对应物，
   改成「包内 .py 行数和」；core 模块数改成「.py + 有 `__init__` 的包目录」= 47。
"""


def main():
    t = DOC.read_text(encoding="utf-8")
    if "第二轮拆分" in t:
        print("  已写过，跳过")
        return 0
    DOC.write_text(t.rstrip() + "\n" + SECTION, encoding="utf-8")
    print("  ✅ docs/重构计划.md 追加「第二轮拆分」一节（+%d 行）"
          % SECTION.count("\n"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
