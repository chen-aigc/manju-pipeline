# -*- coding: utf-8 -*-
"""修两个清理脚本：root 现在有密码了，不能再按空密码连。

背景：
    2026-12-06 上午给 MySQL 做了安全加固，root 从「空密码」改成强随机密码，
    存在 D:\\mysql\\root-password.txt（icacls 只给当前用户读）。
    但这几个脚本还按 `user="root", password=""` 连，于是：
        ERROR 1045 (28000): Access denied for user 'root'@'localhost' (using password: NO)

    结果就是「测试数据清不掉」—— 上午验证链路插进去的那条还留在 MySQL 里。

修法：
    统一从密码文件读。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\deepseek文件区\manju\tools\ops")
HELPER = '''ROOT_PW_FILE = Path(r"D:\\mysql\\root-password.txt")


def _root_pw() -> str:
    """root 密码（2026-12-06 加固后不再是空密码，存在 icacls 收紧的文件里）。"""
    try:
        return ROOT_PW_FILE.read_text(encoding="utf-8").strip()
    except Exception:  # noqa: BLE001
        return ""


'''


def patch(name: str) -> None:
    p = BASE / name
    if not p.exists():
        print("  - 跳过（不存在）: %s" % name)
        return
    t = p.read_text(encoding="utf-8")
    if "_root_pw" in t:
        print("  - 已改过: %s" % name)
        return
    if "def main(" not in t:
        print("  ⚠️ 没有 main(): %s" % name)
        return
    t = t.replace("def main(", HELPER + "def main(", 1)

    # 各类空密码写法
    t = t.replace('user="root", password=""', 'user="root", password=_root_pw()')
    t = t.replace('"-u", "root", "-N", "-B", "-D", "manju", "-e", sql',
                  '"-u", "root", "-p%s" % _root_pw(), "-N", "-B", "-D", "manju", "-e", sql')
    t = t.replace('"-u", "root", "-e", sql',
                  '"-u", "root", "-p%s" % _root_pw(), "-e", sql')
    p.write_text(t, encoding="utf-8")
    print("  ✅ 已改: %s" % name)


def main():
    for name in ("清理MySQL测试数据.py", "裁剪MySQL的daily多余天数.py"):
        patch(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
