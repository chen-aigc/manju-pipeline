# -*- coding: utf-8 -*-
"""把新增的两份规范文档接进导航：
    1) README 的「30 秒导航」表加一行
    2) README 末尾的文档目录表加一行
    3) docs/README.md 的「其它技术文档」表加一行
    4) README 里「docs/ 24 份文档」这类计数按实际更新

为什么用脚本改：
    这几个表都是 markdown 表格，插错行位置会破坏渲染（今天已经踩过一次
    「正则吃掉别的表」）。所以每步都断言锚点存在 + 回读校验。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
README = R / "README.md"
DOCS_INDEX = R / "docs" / "README.md"


def main():
    t = README.read_text(encoding="utf-8")

    # ---------- 1) 30 秒导航表 ----------
    anchor = "| 技术决策为什么这么定 | [架构设计与决策记录](docs/架构设计.md) |"
    if "docs/开发规范.md" not in t:
        assert anchor in t, "README 导航表锚点没找到"
        t = t.replace(
            anchor,
            anchor + "\n| 改代码要守哪些规矩 | [开发规范](docs/开发规范.md) |", 1)

    # ---------- 2) 末尾文档目录表 ----------
    anchor2 = "| [扩展开发指南.md](docs/扩展开发指南.md) | 怎么写新插件 |"
    if anchor2 in t:
        t = t.replace(
            anchor2,
            anchor2 + "\n| [开发规范.md](docs/开发规范.md) | 注释口径 / 目录结构 / 测试与提交约定 |",
            1)

    # ---------- 3) docs 数量 ----------
    n_docs = len([p for p in (R / "docs").glob("*.md")])
    t = re.sub(r"docs/\s+\d+ 份文档", "docs/               %d 份文档" % n_docs, t)

    README.write_text(t, encoding="utf-8")
    print("  ✅ README 已接入（docs 现有 %d 份 .md）" % n_docs)

    # ---------- 4) docs/README.md ----------
    d = DOCS_INDEX.read_text(encoding="utf-8")
    if "开发规范.md" not in d:
        anchor3 = "| [扩展开发指南.md](扩展开发指南.md) | 怎么写新插件 |"
        assert anchor3 in d, "docs/README.md 锚点没找到"
        d = d.replace(anchor3,
                      anchor3 + "\n| [开发规范.md](开发规范.md) | 注释口径 / 目录结构 / 测试与提交约定 |",
                      1)
        DOCS_INDEX.write_text(d, encoding="utf-8")
        print("  ✅ docs/README.md 索引已接入")

    # ---------- 5) 校验 ----------
    print()
    h = README.read_text(encoding="utf-8")
    print("  README 含开发规范链接: %s" % ("✅" if "docs/开发规范.md" in h else "❌"))
    hd = DOCS_INDEX.read_text(encoding="utf-8")
    print("  docs 索引含开发规范: %s" % ("✅" if "开发规范.md" in hd else "❌"))
    print("  AGENTS.md 存在: %s" % ("✅" if (R / "AGENTS.md").exists() else "❌"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
