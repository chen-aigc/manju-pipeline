# -*- coding: utf-8 -*-
"""修一个测试挖出来的真 bug：同一秒内两次备份会互相覆盖。

问题：
    backup_dir_for() 用 time.strftime("%Y%m%d_%H%M%S") 生成目录名，
    精度只到秒。

    而 restore_src() 的流程是：
        1. 先 backup_src() 把当前状态存一份（安全快照）
        2. 再从目标快照恢复

    如果「做快照」和「回滚」在同一秒内发生，
    安全快照的目录名和目标快照的目录名**完全相同** ——
    于是安全快照把那句好代码覆盖掉，回滚时恢复的其实是刚存进去的坏代码。

    这个 bug 只在「快照后立刻回滚」时触发，平时手动操作（隔着几秒）碰不到。

修法：
    目录名冲突时加 _1、_2 后缀，保证每次备份都是独立目录。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\backup.py")
t = P.read_text(encoding="utf-8")

# ---------- 1. 加「唯一目录名」工具 ----------
OLD = '''def backup_dir_for(when: time.struct_time | None = None) -> Path:
    """生成一次备份的目标目录 _backup/db/20261127_053000/"""
    ts = time.strftime("%Y%m%d_%H%M%S", when or time.localtime())
    return BACKUP_ROOT / ts'''

NEW = '''def _unique_dir(root: Path, ts: str) -> Path:
    """在 root 下拿一个不冲突的目录名：ts、ts_1、ts_2……

    为什么需要：
        时间戳精度只到秒。同秒内做两次快照（比如「回滚前先存一份」再
        「真的回滚」）会拿到同一个目录名，后一次把前一次覆盖掉。
        实测这会让我回滚时恢复成刚存进去的坏代码。
    """
    candidate = root / ts
    i = 1
    while candidate.exists():
        candidate = root / ("%s_%d" % (ts, i))
        i += 1
    return candidate


def backup_dir_for(when: time.struct_time | None = None) -> Path:
    """生成一次备份的目标目录 _backup/db/20261127_053000/"""
    ts = time.strftime("%Y%m%d_%H%M%S", when or time.localtime())
    return _unique_dir(BACKUP_ROOT, ts)'''

if "_unique_dir" not in t:
    t = t.replace(OLD, NEW, 1)
    print("  ✅ 加 _unique_dir 工具函数")

# ---------- 2. backup_src 用唯一目录 ----------
OLD2 = '''        target = backup_dir_for()
        target = SRC_ROOT / target.name
        target.mkdir(parents=True, exist_ok=True)'''

NEW2 = '''        ts = time.strftime("%Y%m%d_%H%M%S")
        target = _unique_dir(SRC_ROOT, ts)
        target.mkdir(parents=True, exist_ok=True)'''

if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    print("  ✅ backup_src 用唯一目录")

# ---------- 3. backup_now 也走唯一目录（backup_dir_for 已处理）----------
# backup_dir_for 现在返回唯一目录，backup_now 里已 mkdir，无需再改

P.write_text(t, encoding="utf-8")

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ backup.py 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
