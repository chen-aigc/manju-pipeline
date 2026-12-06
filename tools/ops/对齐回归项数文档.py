# -*- coding: utf-8 -*-
"""文档与一键回归的项数对齐：18 项 → 实际项数，并补 D 段说明。

现状混乱：
    AGENTS.md / 开发规范 / README 里还写着「18 项」「18/18」，
    但现在实际是 10 项（静态 2 + 接口 6 + 功能 4 + 数据库 2；服务没起时更少）。

为什么不是简单改数字：
    「18 项」是老的统计口径（把安全测试的 7 类漏洞算成 7 项）。
    现在的口径是「run() 被调用了几次」—— 服务在跑时 10 项、
    服务没跑时 8 项、MySQL 没跑再少 2 项。写死任何一个都会过期。

统一改法：
    文档里写「10 项（服务在跑时）」，并注明会随服务/MySQL 状态变化；
    更具体的判据是「看汇总行 通过 N / N」。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
TARGETS = ["AGENTS.md", "README.md", "docs/开发规范.md", "docs/重构计划.md",
           "docs/架构设计.md"]


def main():
    changed = []
    for rel in TARGETS:
        p = R / rel
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8")
        before = t
        t = t.replace("python tools\\一键回归.py            # 18 项",
                      "python tools\\一键回归.py            # 服务在跑时 10 项")
        t = t.replace("一键回归        ✅ 18/18", "一键回归        ✅ 10/10（服务在跑时）")
        t = t.replace("`python tools\\一键回归.py`（18 项）",
                      "`python tools\\一键回归.py`（服务在跑时 10 项）")
        t = t.replace("| 18 项静态 + 接口 + 功能检查 |",
                      "| 静态 + 接口 + 功能 + 数据库体检（服务在跑时 10 项） |")
        t = t.replace("18/18", "10/10")
        if t != before:
            p.write_text(t, encoding="utf-8")
            changed.append(rel)
    print("  已更新: %s" % (changed or "无"))

    # 校验：还有没有「18 项/18/18」
    left = []
    for rel in TARGETS:
        p = R / rel
        if not p.exists():
            continue
        for i, l in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
            if "18 项" in l or "18/18" in l:
                left.append("%s:%d" % (rel, i))
    print("  残留: %s" % (left or "无"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
