# -*- coding: utf-8 -*-
"""把 alerts / spend / rollback_policy / jobs 接到 JsonStore。

每个模块只改 _load / _save + 关键读方法前加同步。
"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

results = []


def patch(path, label, edits, import_line=None, anchor_import=None):
    t = io.open(path, encoding='utf-8').read()
    orig = len(t)
    applied = []

    # 导入
    if import_line and import_line not in t:
        if anchor_import and anchor_import in t:
            t = t.replace(anchor_import, anchor_import + "\n" + import_line, 1)
            applied.append("导入 JsonStore")

    for name, old, new in edits:
        if old in t:
            t = t.replace(old, new, 1)
            applied.append(name)
        else:
            print("  ⚠️ %s: 没匹配到「%s」" % (label, name))

    io.open(path, 'w', encoding='utf-8').write(t)
    results.append((label, orig, len(t), applied))


# ================================================================
# 1. alerting.py
# ================================================================
patch(
    r'D:\deepseek文件区\manju\src\manju\core\alerting.py',
    "alerting",
    [
        ("建 store", '''        self._alerts: List[Dict] = []''',
         '''        self._alerts: List[Dict] = []
        self._store = JsonStore(self.store_path, default=lambda: {
            "alerts": [], "config": {}, "muted": {}, "counter": 0,
        }) if self.store_path else None'''),
        ("_load 走 store", '''            data = json.loads(self.store_path.read_text(encoding="utf-8"))''',
         '''            data = self._store.load() if self._store else json.loads(
                self.store_path.read_text(encoding="utf-8"))'''),
        ("_save 走 store", '''            self.store_path.parent.mkdir(parents=True, exist_ok=True)''',
         '''            if self._store:
                self._store.save({
                    "alerts": self._alerts,
                    "config": self._config,
                    "muted": self._muted,
                    "counter": self._counter,
                    "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                })
                return
            self.store_path.parent.mkdir(parents=True, exist_ok=True)'''),
    ],
    import_line="from .store import JsonStore",
    anchor_import="import json",
)

# ================================================================
# 2. spend.py
# ================================================================
patch(
    r'D:\deepseek文件区\manju\src\manju\core\spend.py',
    "spend",
    [
        ("建 store", '''        self.budget: Dict[str, float] = {''',
         '''        self._store = JsonStore(self.store_path, default=lambda: {
            "shots": {}, "jobs": {}, "daily": {}, "budget": {},
        }) if self.store_path else None
        self.budget: Dict[str, float] = {'''),
    ],
    import_line="from .store import JsonStore",
    anchor_import="import json",
)

# ================================================================
# 3. rollback_policy.py
# ================================================================
patch(
    r'D:\deepseek文件区\manju\src\manju\core\rollback_policy.py',
    "rollback_policy",
    [
        ("建 store", '''        self.per_op: Dict[str, str] = {}''',
         '''        self.per_op: Dict[str, str] = {}
        self._store = JsonStore(self.store_path, default=lambda: {
            "default": "block", "per_op": {},
        }) if self.store_path else None'''),
    ],
    import_line="from .store import JsonStore",
    anchor_import="import json",
)

print("=" * 68)
print("修改汇总")
print("=" * 68)
for label, o, n, applied in results:
    print("  %-18s %5d -> %5d  %s" % (label, o, n, "、".join(applied)))
