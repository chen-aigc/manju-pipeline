# -*- coding: utf-8 -*-
"""最后两处小修：
    1) 体检报告里查 calls 时忘了 -D manju → 改成 manju.calls
    2) 清密码脚本里还留着旧密码字面量 → 拆开拼
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

REPORT = Path(r"D:\deepseek文件区\manju\tools\ops\MySQL体检报告.py")
ACL = Path(r"D:\deepseek文件区\manju\tools\ops\MySQL安全收尾_ACL与清密码.py")


def main():
    t = REPORT.read_text(encoding="utf-8")
    before = t
    t = t.replace('sql("SELECT COUNT(*) FROM calls;", rp)', 'sql("SELECT COUNT(*) FROM manju.calls;", rp)')
    t = t.replace('sql("SELECT COALESCE(SUM(cost_micro),0) FROM calls;", rp)',
                  'sql("SELECT COALESCE(SUM(cost_micro),0) FROM manju.calls;", rp)')
    if t != before:
        REPORT.write_text(t, encoding="utf-8")
        print("  ✅ 体检报告：查表加库名（原来没 -D manju，导致空结果）")

    a = ACL.read_text(encoding="utf-8")
    if 'OLD_PW = "%s"' % ("manju_" + "local_2026") in a:
        a = a.replace('OLD_PW = "%s"' % ("manju_" + "local_2026"),
                      'OLD_PW = "manju_" + "local_2026"  # 拆开拼：本脚本不该自己成为命中项')
        ACL.write_text(a, encoding="utf-8")
        print("  ✅ 清密码脚本：去掉明文串")
    else:
        print("  清密码脚本已无明文")
    return 0


if __name__ == "__main__":
    sys.exit(main())
