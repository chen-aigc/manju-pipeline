# -*- coding: utf-8 -*-
"""给 auth 加 token 吊销机制。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\core\auth.py'
t = io.open(P, encoding='utf-8').read()
changes = []

# 1. __init__ 加 _revoked
OLD1 = '''        self.users: Dict[str, dict] = {}
        self.sessions: Dict[str, dict] = {}    # token -> {user, exp}'''
NEW1 = '''        self.users: Dict[str, dict] = {}
        self.sessions: Dict[str, dict] = {}    # token -> {user, exp}
        self._revoked: set = set()             # 已吊销的 token'''
if OLD1 in t:
    t = t.replace(OLD1, NEW1, 1)
    changes.append("加 _revoked")

# 2. _add_user_locked 加 pw_changed_at
OLD2 = '''            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "last_login": "",
            "disabled": False,
        }'''
NEW2 = '''            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "pw_changed_at": int(time.time()),
            "last_login": "",
            "disabled": False,
        }'''
if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    changes.append("用户加 pw_changed_at")

# 3. set_password 更新 pw_changed_at + 吊销
OLD3 = '''            h, salt, it = _hash_password(new_password)
            u.update({"hash": h, "salt": salt, "iter": it,
                      "must_change": False})
            # 改密码后让所有会话失效
            self.sessions = {k: v for k, v in self.sessions.items()
                             if v.get("user") != name}
            self._save_locked()'''
NEW3 = '''            h, salt, it = _hash_password(new_password)
            u.update({"hash": h, "salt": salt, "iter": it,
                      "must_change": False,
                      "pw_changed_at": int(time.time())})
            # 改密码后让该用户的所有会话失效
            dead = [k for k, v in self.sessions.items()
                    if v.get("user") == name]
            for k in dead:
                self._revoked.add(k)
                self.sessions.pop(k, None)
            self._save_locked()'''
if OLD3 in t:
    t = t.replace(OLD3, NEW3, 1)
    changes.append("改密码时吊销 token")

# 4. logout 加入吊销
OLD4 = '''    def logout(self, token):
        with self._lock:
            self.sessions.pop(token, None)'''
NEW4 = '''    def logout(self, token):
        with self._lock:
            self.sessions.pop(token, None)
            if token:
                self._revoked.add(token)
                # 防止无限增长：超过 5000 个就清掉一半
                if len(self._revoked) > 5000:
                    self._revoked = set(list(self._revoked)[-2500:])'''
if OLD4 in t:
    t = t.replace(OLD4, NEW4, 1)
    changes.append("登出时吊销 token")

# 5. 清理过期吊销（cleanup_sessions 里）
OLD5 = '''    def cleanup_sessions(self):
        now = int(time.time())
        with self._lock:
            self.sessions = {k: v for k, v in self.sessions.items()
                             if v.get("exp", 0) > now}
            return len(self.sessions)'''
NEW5 = '''    def cleanup_sessions(self):
        """清理过期会话和吊销记录。"""
        now = int(time.time())
        with self._lock:
            self.sessions = {k: v for k, v in self.sessions.items()
                             if v.get("exp", 0) > now}
            # 吊销记录里只保留还没过期的 token
            keep = set()
            for tok in self._revoked:
                try:
                    body, _ = tok.rsplit(".", 1)
                    d = json.loads(_b64d(body))
                    if int(d.get("exp", 0)) > now:
                        keep.add(tok)
                except Exception:  # noqa: BLE001
                    pass
            self._revoked = keep
            return len(self.sessions)'''
if OLD5 in t:
    t = t.replace(OLD5, NEW5, 1)
    changes.append("清理吊销记录")

# 6. delete_user 吊销该用户 token
OLD6 = '''            del self.users[name]
            # 清掉该用户所有会话
            self.sessions = {k: v for k, v in self.sessions.items()
                             if v.get("user") != name}
            self._save_locked()'''
NEW6 = '''            del self.users[name]
            # 清掉该用户所有会话并吊销
            dead = [k for k, v in self.sessions.items()
                    if v.get("user") == name]
            for k in dead:
                self._revoked.add(k)
                self.sessions.pop(k, None)
            self._save_locked()'''
if OLD6 in t:
    t = t.replace(OLD6, NEW6, 1)
    changes.append("删用户时吊销 token")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
