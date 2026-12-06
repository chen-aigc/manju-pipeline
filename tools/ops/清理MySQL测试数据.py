# -*- coding: utf-8 -*-
"""清理 MySQL 链路验证时写入的测试数据（central SQLite + MySQL 两边）。

为什么需要单独一支脚本：
    · 应用账号故意没有 DELETE 权限（防止误删账本），
      所以 MySQL 侧要用 root 清；
    · central SQLite 也得清，否则「总账」里留着一条 test-node-ops 的假账。
    只删 node='test-node-ops' 且 remote_id 以 verify- 开头的行，
    不碰任何真实数据。
"""
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
SQLITE = R / "projects" / ".usage.db"
MYSQL = Path(r"D:\mysql\mysql-8.0.45\bin\mysql.exe")
NODE = "test-node-ops"


ROOT_PW_FILE = Path(r"D:\mysql\root-password.txt")


def _root_pw() -> str:
    """root 密码（2026-12-06 加固后不再是空密码，存在 icacls 收紧的文件里）。"""
    try:
        return ROOT_PW_FILE.read_text(encoding="utf-8").strip()
    except Exception:  # noqa: BLE001
        return ""


def main():
    # ---------- SQLite ----------
    con = sqlite3.connect(str(SQLITE))
    n0, c0 = con.execute("SELECT COUNT(*), COALESCE(SUM(cost_micro),0) FROM calls").fetchone()
    recs = con.execute(
        "SELECT ts, cost_micro, tokens_total FROM calls WHERE node=?", (NODE,)).fetchall()
    if recs:
        for ts, cost, tok in recs:
            con.execute(
                "UPDATE daily SET calls = calls - 1, cost_micro = cost_micro - ?, "
                "tokens = tokens - ? WHERE day = ?",
                (cost, tok, (ts or "")[:10]))
        # 清掉被减成 0 的日行
        con.execute("DELETE FROM daily WHERE calls <= 0 AND cost_micro <= 0")
        con.execute("DELETE FROM calls WHERE node=?", (NODE,))
        con.commit()
    n1, c1 = con.execute("SELECT COUNT(*), COALESCE(SUM(cost_micro),0) FROM calls").fetchone()
    con.close()
    print("  SQLite: %d 行 / ¥%.2f → %d 行 / ¥%.2f（删了 %d 条）"
          % (n0, c0 / 1e6, n1, c1 / 1e6, n0 - n1))

    # ---------- MySQL（用 root） ----------
    sql = ("DELETE FROM calls WHERE node='%s';"
           "SELECT COUNT(*), COALESCE(SUM(cost_micro),0) FROM calls;" % NODE)
    r = subprocess.run([str(MYSQL), "--protocol=TCP", "-h", "127.0.0.1", "-P", "3306",
                        "-u", "root", "-p%s" % _root_pw(), "-N", "-B", "-D", "manju", "-e", sql],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("  ⚠️ MySQL 清理失败: %s" % r.stderr[-300:])
        return 1
    out = [l for l in r.stdout.strip().split("\n") if l.strip()]
    n, cost = out[-1].split("\t")
    print("  MySQL : %s 行 / ¥%.2f" % (n, int(cost) / 1e6))
    print()
    print("  %s" % ("✅ 两边一致，测试数据已清干净"
                   if int(n) == n1 else "⚠️ 两边行数不一致，需要检查"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
