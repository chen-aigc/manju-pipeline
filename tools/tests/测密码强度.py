# -*- coding: utf-8 -*-
"""测试密码强度策略"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju.core.auth import validate_password, password_strength

print("=" * 68)
print("密码强度校验测试")
print("=" * 68)

print()
print("应该拒绝的:")
bad = [
    ("123456", ""),
    ("12345678", ""),
    ("password", ""),
    ("admin123", ""),
    ("admin123456", "admin"),
    ("abc123", ""),
    ("aaaa1234", ""),
    ("abcdefg1", ""),
    ("123456789", ""),
    ("password1", ""),
    ("qwerty123", ""),
    ("abc", ""),
    ("a1", ""),
    ("manju123", ""),
    ("1qaz2wsx", ""),
]
rejected = 0
for pw, user in bad:
    ok, why = validate_password(pw, username=user)
    if not ok:
        rejected += 1
        print("  ✅ %-16s → %s" % (pw if pw else "(空)", why))
    else:
        print("  ❌ %-16s → 通过了！！" % pw)

print()
print("应该接受的:")
good = [
    ("Xk9#mPq2", "admin"),
    ("Tr0ub4dor&3", ""),
    ("月光下的断剑2024", ""),
    ("MyP@ssw0rd!", ""),
    ("aB3$kL9m", ""),
    ("断剑月白Ab1", ""),
]
accepted = 0
for pw, user in good:
    ok, why = validate_password(pw, username=user)
    if ok:
        accepted += 1
        score, desc = password_strength(pw)
        print("  ✅ %-18s → 通过（强度 %d/%s）" % (pw, score, desc))
    else:
        print("  ❌ %-18s → %s" % (pw, why))

print()
print("=" * 68)
print("结果: 拒绝 %d/%d，接受 %d/%d"
      % (rejected, len(bad), accepted, len(good)))
print("=" * 68)

print()
print("强度评分示例:")
for pw in ["123456", "12345678", "password1", "Admin123",
           "Xk9#mPq2", "Tr0ub4dor&3xyz", "月光下的断剑2024"]:
    score, desc = password_strength(pw)
    bar = "█" * (score // 5)
    print("  %-20s %3d %s  %s" % (pw, score, bar.ljust(20), desc))
