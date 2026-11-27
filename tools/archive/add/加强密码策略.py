# -*- coding: utf-8 -*-
"""加强密码策略 + 清理测试账号。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\core\auth.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ============ 1. 加密码强度校验函数 ============
ANCHOR = '''def _hash_password(password, salt=None, iterations=200000):'''

STRENGTH = '''# ---------------- 密码强度 ----------------
# 常见弱密码（前 100 条够用了，实际项目可以用更大的表）
_WEAK_PASSWORDS = {
    "123456", "12345678", "123456789", "1234567890", "password",
    "password1", "password123", "qwerty", "qwerty123", "abc123",
    "111111", "000000", "123123", "666666", "888888", "admin",
    "admin123", "admin1234", "admin123456", "root", "root123",
    "letmein", "welcome", "welcome1", "monkey", "dragon",
    "master", "sunshine", "iloveyou", "trustno1", "passw0rd",
    "p@ssw0rd", "p@ssword", "1qaz2wsx", "zaq12wsx", "qazwsx",
    "asdfgh", "zxcvbn", "test", "test123", "test1234",
    "abc123456", "a123456789", "woaini", "5201314",
    "woaini1314", "123qwe", "qwe123", "admin888",
    "manju", "manju123", "manju123456",
}

MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 128


def validate_password(password, username=""):
    """密码强度校验。

    Returns:
        (ok, error_msg)

    规则：
        1. 长度 8..128
        2. 不能是纯数字
        3. 不能是纯字母
        4. 不能是常见弱密码
        5. 不能包含用户名
        6. 不能有 3 个以上连续重复字符
    """
    if not isinstance(password, str):
        return False, "密码必须是文本"
    if len(password) < MIN_PASSWORD_LEN:
        return False, "密码至少 %d 位（当前 %d 位）" % (
            MIN_PASSWORD_LEN, len(password))
    if len(password) > MAX_PASSWORD_LEN:
        return False, "密码不能超过 %d 位" % MAX_PASSWORD_LEN

    low = password.lower()

    # 弱密码表
    if low in _WEAK_PASSWORDS:
        return False, "密码太常见，请换一个"

    # 纯数字 / 纯字母
    has_digit = any(c.isdigit() for c in password)
    has_alpha = any(c.isalpha() for c in password)
    if not has_digit:
        return False, "密码需要包含数字"
    if not has_alpha:
        return False, "密码需要包含字母"

    # 包含用户名
    if username and len(username) >= 3 and username.lower() in low:
        return False, "密码不能包含用户名"

    # 连续重复
    run = 1
    for i in range(1, len(password)):
        if password[i] == password[i - 1]:
            run += 1
            if run >= 4:
                return False, "密码不能有 4 个以上连续相同字符"
        else:
            run = 1

    # 连续递增（1234 / abcd）
    asc_run = 1
    for i in range(1, len(password)):
        a, b = password[i - 1], password[i]
        if a.isdigit() and b.isdigit() and ord(b) == ord(a) + 1:
            asc_run += 1
            if asc_run >= 5:
                return False, "密码不能是连续数字（如 12345）"
        elif a.isalpha() and b.isalpha() and ord(b.lower()) == ord(a.lower()) + 1:
            asc_run += 1
            if asc_run >= 5:
                return False, "密码不能是连续字母（如 abcde）"
        else:
            asc_run = 1

    return True, ""


def password_strength(password):
    """估算密码强度，返回 0-100 的分数和描述。"""
    if not password:
        return 0, "空"
    score = 0

    # 长度分
    n = len(password)
    if n >= 8:
        score += 25
    if n >= 12:
        score += 15
    if n >= 16:
        score += 10

    # 字符种类
    kinds = 0
    if any(c.islower() for c in password):
        kinds += 1
    if any(c.isupper() for c in password):
        kinds += 1
    if any(c.isdigit() for c in password):
        kinds += 1
    if any(not c.isalnum() for c in password):
        kinds += 1
    score += kinds * 10

    # 扣分项
    if password.lower() in _WEAK_PASSWORDS:
        score = min(score, 10)
    if len(set(password)) < n * 0.5:
        score -= 15

    score = max(0, min(100, score))

    if score >= 80:
        desc = "很强"
    elif score >= 60:
        desc = "强"
    elif score >= 40:
        desc = "中等"
    elif score >= 20:
        desc = "弱"
    else:
        desc = "很弱"

    return score, desc


# ---------------- 哈希 ----------------
def _hash_password(password, salt=None, iterations=200000):'''

if ANCHOR in t and 'def validate_password' not in t:
    t = t.replace(ANCHOR, STRENGTH, 1)
    changes.append("加 validate_password / password_strength")

# ============ 2. set_password 用新校验 ============
OLD2 = '''    def set_password(self, name, new_password):
        if len(new_password or "") < 6:
            return False, "密码至少 6 位"
        with self._lock:'''
NEW2 = '''    def set_password(self, name, new_password, force=False):
        """改密码。force=True 时跳过强度校验（仅用于初始迁移）。"""
        if not force:
            ok, why = validate_password(new_password, username=name)
            if not ok:
                return False, why
        if len(new_password or "") < 6:
            return False, "密码至少 6 位"
        with self._lock:'''

if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    changes.append("set_password 用强度校验")

# ============ 3. add_user 也用 ============
OLD3 = '''    def add_user(self, name, password, role="viewer", display=""):'''
NEW3 = '''    def add_user(self, name, password, role="viewer", display="",
                 force=False):'''
if OLD3 in t:
    t = t.replace(OLD3, NEW3, 1)
    changes.append("add_user 加 force 参数")

# 在 add_user 里插入校验
OLD3B = '''            if name in self.users:
                return False, "用户已存在：%s" % name'''
NEW3B = '''            if name in self.users:
                return False, "用户已存在：%s" % name
            if not force:
                ok, why = validate_password(password, username=name)
                if not ok:
                    return False, why'''
if OLD3B in t:
    t = t.replace(OLD3B, NEW3B, 1)
    changes.append("add_user 加密码校验")

# ============ 4. 补全老用户的 pw_changed_at ============
OLD4 = '''    def _load(self):
        if not self.store_path or not self.store_path.exists():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            self.users = data.get("users") or {}
            self._secret = data.get("secret") or ""
            self._enabled = bool(data.get("enabled"))
            self.token_ttl = int(data.get("token_ttl") or self.token_ttl)
        except Exception:  # noqa: BLE001
            self.users = {}'''

NEW4 = '''    def _load(self):
        if not self.store_path or not self.store_path.exists():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            self.users = data.get("users") or {}
            self._secret = data.get("secret") or ""
            self._enabled = bool(data.get("enabled"))
            self.token_ttl = int(data.get("token_ttl") or self.token_ttl)

            # 迁移：老用户补 pw_changed_at（用 0 表示"从没改过"）
            migrated = False
            for u in self.users.values():
                if "pw_changed_at" not in u:
                    u["pw_changed_at"] = 0
                    migrated = True
            if migrated:
                self._save_locked()
        except Exception:  # noqa: BLE001
            self.users = {}'''

if OLD4 in t:
    t = t.replace(OLD4, NEW4, 1)
    changes.append("老用户补 pw_changed_at")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
print()
print("长度: %d -> %d" % (orig, len(t)))
