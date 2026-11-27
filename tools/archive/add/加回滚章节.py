# -*- coding: utf-8 -*-
"""往 README 的备份章节里补「代码快照与回滚」。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)
F = BT * 3
P = Path(r"D:\deepseek文件区\manju\README.md")
t = P.read_text(encoding="utf-8")

NEW = """### 代码快照与回滚

改代码改出问题了，能退回上一个能跑的状态。

```bash
# 改之前先快照
python -m manju.core.backup src

# 改完发现问题，回滚
python -m manju.core.backup src-restore 20261126_220534

# 看有哪些快照
python -m manju.core.backup src-list
```

| 特性 | 说明 |
|---|---|
| **保留份数** | 最近 5 份（每份约 4 MB） |
| **服务在跑** | 拒绝回滚（提示先停服务，否则改了不生效） |
| **回滚前** | 自动把当前状态也快照一份（回滚错了还能再退回来） |
| **回滚后** | 自动编译检查，列出有语法错误的文件 |

**验证过的事：**

```
服务在跑时回滚       → 被拒绝                    ✅
故意改坏 circuit.py  → 编译失败（预期）           ✅
回滚                 → 119 个 .py 全部恢复        ✅
回滚后               → 编译全部通过                ✅
回滚前安全快照       → 自动生成，可再退回来        ✅
```

**代码快照和数据备份是分开的：**

```
_backup/
├── db/    数据备份（账本、JSON 配置）—— 自动
└── src/   代码快照（整个 src/）      —— 手动
```

数据备份每次启动自查，代码快照手动做 —— 因为改代码是人为动作，
改之前自己决定要不要留退路，比「每次启动都存一份」更合理。

"""

anchor = "### 验证过的事"
if "### 代码快照与回滚" in t:
    print("⚠️ 已存在")
    sys.exit(0)

if anchor not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

print("✅ README 加了代码快照章节")
print("   %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
