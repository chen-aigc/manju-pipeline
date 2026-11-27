# -*- coding: utf-8 -*-
"""修正复盘文档里的数据错误。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

P = Path(r'D:\deepseek文件区\求职材料\07_项目复盘_完整版.md')
t = P.read_text(encoding='utf-8')

# 1. 修正残留数字
t = t.replace('3500 行）和 `index.html`', '3932 行）和 `index.html`')
t = t.replace('122 个 |', '128 个 |')
t = t.replace('122 个端点', '128 个端点')

# 2. 章节标题补 atomic.py
t = t.replace(
    '## 3.2 跨进程状态同步（store.py + lock.py）',
    '## 3.2 跨进程状态同步（store.py + lock.py + atomic.py）')

# 3. 在根因后插入三个模块分工
OLD = '**根因：`read → modify → write` 这三步之间没有任何互斥，进程 A 读完之后进程 B 也读了，然后 A 写、B 写，B 覆盖 A。**'

NEW = OLD + '''

### 三个模块的分工

这块拆成三个文件，各管一件事：

| 模块 | 行数 | 职责 |
|---|---|---|
| `lock.py` | 220 | 只管文件锁的获取和释放（`msvcrt` / `fcntl` 双实现） |
| `atomic.py` | 219 | 只管原子写：临时文件 + `os.replace`，避免读到半截文件 |
| `store.py` | 337 | 组合上面两个：读改写全程持锁、mtime 检测、损坏自愈 |

**为什么分开：** 锁和原子写是通用能力，后面 `usage_db`、`versioning`、`trash` 也在用它们。如果都塞进 `store.py`，其他模块就得 import 一整个状态管理器才能拿到锁。'''

t = t.replace(OLD, NEW, 1)

P.write_text(t, encoding='utf-8')
print('✅ 已修正')

print()
print('=== 残留检查 ===')
bad = False
for pat in ['27,996', '1500 行', '3500 行', '122 个']:
    if pat in t:
        print('  ⚠️ 仍有:', pat)
        bad = True
if not bad:
    print('  ✅ 全部修正')

print()
print('总字数: %d' % len(t))
