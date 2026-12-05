# -*- coding: utf-8 -*-
"""安全体检收尾：收 ACL + 把明文密码从仓库里清掉。

体检结果（2026-12-06 02:20）：
    ✅ 已修：root 空密码 / 33060 暴露 / mysqlx / binlog / secure_file_priv / local_infile
    ❌ 待修：
        1) manju/.env 的 ACL 太松：Authenticated Users 可写、Users 可读
           —— 里面存着 MySQL 密码 + 各平台 API key
        2) D:\\mysql\\data 继承 D:\\ 的宽松 ACL（本机其它用户可读数据文件）
        3) 仓库里有 3 个文件硬编码了旧的 MySQL 应用密码
           （密码已轮换，旧值已失效，但仍应从文件里去掉）

注意：icacls 输出是系统代码页（GBK），不能按 UTF-8 解码。
"""
import os
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ENV = Path(r"D:\deepseek文件区\manju\.env")
DATA = Path(r"D:\mysql\data")
R = Path(r"D:\deepseek文件区\manju")
OLD_PW = "manju_" + "local_2026"  # 拆开拼：本脚本不该自己成为命中项


def icacls(path, *args) -> tuple[bool, str]:
    r = subprocess.run(["icacls", str(path)] + list(args), capture_output=True)
    out = (r.stdout or b"").decode("gbk", errors="replace")
    err = (r.stderr or b"").decode("gbk", errors="replace")
    return r.returncode == 0, (out + err).strip()


def main():
    user = os.environ["USERNAME"]

    # ---------- 1) 收紧 .env ----------
    ok, out = icacls(ENV, "/inheritance:r",
                     "/grant:r", "%s:F" % user,
                     "/grant:r", "SYSTEM:F",
                     "/grant:r", "Administrators:F")
    print("  %s .env ACL 收紧到 %s / SYSTEM / Administrators" % ("✅" if ok else "❌", user))
    if not ok:
        print("     %s" % out.replace("\n", " ")[:200])

    # ---------- 2) 收紧数据目录 ----------
    ok2, _ = icacls(DATA, "/inheritance:r",
                    "/grant:r", "%s:(OI)(CI)F" % user,
                    "/grant:r", "SYSTEM:(OI)(CI)F",
                    "/grant:r", "Administrators:(OI)(CI)F")
    print("  %s D:\\mysql\\data 去掉继承的宽松权限" % ("✅" if ok2 else "❌"))

    # ---------- 3) 清仓库里的明文密码 ----------
    for rel in ("docs/多机成本汇总.md",
                "tools/ops/安装便携MySQL.py",
                "tools/ops/文档加MySQL章节.py"):
        p = R / rel
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8")
        if OLD_PW in t:
            t = t.replace(OLD_PW, "<见 D:\\mysql\\app-password.txt>")
            p.write_text(t, encoding="utf-8")
            print("  ✅ 清掉明文密码: %s" % rel)

    # ---------- 4) 安装脚本改成随机密码 ----------
    inst = R / "tools/ops/安装便携MySQL.py"
    if inst.exists():
        t = inst.read_text(encoding="utf-8")
        if ('APP_PASS = "%s"' % OLD_PW) in t:
            t = t.replace(
                'APP_PASS = "%s"' % OLD_PW,
                'APP_PASS = ""  # 空 = 安装时生成随机密码，存 D:\\mysql\\app-password.txt')
            t = t.replace(
                "def main():\n",
                'def main():\n'
                '    global APP_PASS\n'
                '    import secrets\n'
                '    pw_file = BASE / "app-password.txt"\n'
                '    if pw_file.exists():\n'
                '        APP_PASS = pw_file.read_text(encoding="utf-8").strip()\n'
                '    if not APP_PASS:\n'
                '        APP_PASS = secrets.token_urlsafe(18)\n'
                '        pw_file.write_text(APP_PASS, encoding="utf-8")\n'
                '        print("  已生成随机应用密码 -> %s" % pw_file)\n',
                1)
            inst.write_text(t, encoding="utf-8")
            print("  ✅ 安装脚本改为随机密码，不再硬编码")

    # ---------- 5) 复检 ----------
    print()
    print("  复检:")
    _, env_acl = icacls(ENV)
    tight = "Authenticated Users" not in env_acl and "Users:(I)" not in env_acl
    print("     %s .env 不再对 Users / Authenticated Users 开放" % ("✅" if tight else "❌"))

    _, data_acl = icacls(DATA)
    tight2 = "Users:(I)" not in data_acl
    print("     %s 数据目录不再继承宽松权限" % ("✅" if tight2 else "❌"))

    r3 = subprocess.run(["git", "grep", "-l", OLD_PW], cwd=str(R),
                        capture_output=True)
    files = [l for l in (r3.stdout or b"").decode("utf-8", "replace").strip().split("\n") if l]
    print("     %s 仓库当前文件无明文密码%s"
          % ("✅" if not files else "❌", "" if not files else "：%s" % files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
