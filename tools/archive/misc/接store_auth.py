# -*- coding: utf-8 -*-
"""把 auth / alerts / spend / rollback_policy / jobs 接到 JsonStore。

策略：
    不重写模块，只替换 _load / _save 两个方法，
    让它们走 JsonStore（自带 mtime 检测 + 跨进程锁）。
    对外接口完全不变。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

changes = []

# ================================================================
# 1. auth.py
# ================================================================
P = r'D:\deepseek文件区\manju\src\manju\core\auth.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)

# 1a. 导入 JsonStore
if 'from .store import JsonStore' not in t:
    OLD_IMP = '''import base64
import hashlib'''
    NEW_IMP = '''import base64
import hashlib

from .store import JsonStore'''
    if OLD_IMP in t:
        t = t.replace(OLD_IMP, NEW_IMP, 1)
        changes.append("auth: 导入 JsonStore")

# 1b. __init__ 里建 store
OLD_INIT = '''        self.users: Dict[str, dict] = {}
        self.sessions: Dict[str, dict] = {}    # token -> {user, exp}
        self._revoked: set = set()             # 已吊销的 token'''
NEW_INIT = '''        self.users: Dict[str, dict] = {}
        self.sessions: Dict[str, dict] = {}    # token -> {user, exp}
        self._revoked: set = set()             # 已吊销的 token
        # 跨进程同步的持久化层
        self._store = JsonStore(self.store_path, default=lambda: {
            "users": {}, "secret": "", "enabled": False,
            "token_ttl": 7 * 24 * 3600,
        }) if self.store_path else None'''
if OLD_INIT in t:
    t = t.replace(OLD_INIT, NEW_INIT, 1)
    changes.append("auth: 建 JsonStore")

# 1c. _load 走 store
OLD_LOAD = '''    def _load(self):
        if not self.store_path or not self.store_path.exists():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            self.users = data.get("users") or {}
            self._secret = data.get("secret") or ""
            self._enabled = bool(data.get("enabled"))
            self.token_ttl = int(data.get("token_ttl") or self.token_ttl)'''
NEW_LOAD = '''    def _load(self):
        if not self._store:
            return
        try:
            data = self._store.load()   # 自动检测外部改动
            self.users = data.get("users") or {}
            self._secret = data.get("secret") or ""
            self._enabled = bool(data.get("enabled"))
            self.token_ttl = int(data.get("token_ttl") or self.token_ttl)'''
if OLD_LOAD in t:
    t = t.replace(OLD_LOAD, NEW_LOAD, 1)
    changes.append("auth: _load 走 store")

# 1d. _save_locked 走 store
OLD_SAVE = '''    def _save_locked(self):
        if not self.store_path:
            return
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)'''
NEW_SAVE = '''    def _save_locked(self):
        if not self._store:
            return
        try:
            self._store.save({
                "users": self.users,
                "secret": self._secret,
                "enabled": self._enabled,
                "token_ttl": self.token_ttl,
                "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            })
            return
        except Exception as exc:  # noqa: BLE001
            print("[auth] 保存失败：%r" % exc)
            return
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)'''
if OLD_SAVE in t:
    t = t.replace(OLD_SAVE, NEW_SAVE, 1)
    changes.append("auth: _save_locked 走 store")

# 1e. 关键操作前强制重载（set_enabled / verify / login）
OLD_SE = '''    def set_enabled(self, on):
        with self._lock:
            self._enabled = bool(on)'''
NEW_SE = '''    def set_enabled(self, on):
        with self._lock:
            self._load()        # 先同步外部改动
            self._enabled = bool(on)'''
if OLD_SE in t:
    t = t.replace(OLD_SE, NEW_SE, 1)
    changes.append("auth: set_enabled 前重载")

OLD_EN = '''    def enabled(self):
        return bool(self._enabled)'''
NEW_EN = '''    def enabled(self):
        """鉴权是否开启。每次读文件，确保多进程一致。"""
        try:
            self._load()
        except Exception:  # noqa: BLE001
            pass
        return bool(self._enabled)'''
if OLD_EN in t:
    t = t.replace(OLD_EN, NEW_EN, 1)
    changes.append("auth: enabled 每次重载")

io.open(P, 'w', encoding='utf-8').write(t)
print("auth.py: %d -> %d" % (orig, len(t)))

print()
print("修改:")
for c in changes:
    print("  -", c)
