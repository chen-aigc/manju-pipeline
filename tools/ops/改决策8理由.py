# -*- coding: utf-8 -*-
"""把 11_技术决策记录里的决策 8 改成「三笔账」版（存储 / 运维 / 安全）。

用户补充的两个关键事实（比原来的论证硬得多）：
    1. 8 TB 一年对漫剧公司不够 —— 按实测重算：
       一集整章目录 1,258 MB（含中间产物），月产 6 部的 3 人团队
       一年 7.3 TB，8 TB 只够 1.1 年。原来说「8TB 一次性 ¥1000
       五年不花钱」是错的。
    2. 云安全没法保证 —— 小公司没有安全团队。

所以决策 8 的论证从一笔账变成三笔：
    ① 存储：视频资产体量 + 云按存量计费且没人删 → 账单只涨
    ② 运维：没有专职运维，分布式故障排查面翻几倍，成本只能由人扛
    ③ 安全（最致命）：上公网要暴露 API Key / 未上线剧本 / 版权素材 /
       客户数据；没团队时没人巡检没人打补丁。所以默认「减少暴露面」。

这个脚本只做文本替换（md + docx），不重排段落 —— 上次重排把简历搞坏过一次。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

MAT = Path(r"D:\deepseek文件区\求职材料")
MD = MAT / "11_技术决策记录.md"
DOCX = MAT / "11_技术决策记录.docx"

# 决策 8 那一行（表格）
OLD_ROW = ("| 8 | 单机 + 本机回环 | 云上分布式（K8s/队列/DB/对象存储） "
           "| 多人同时用会冲突，不能横向扩 | 团队 > 2 人且能承担云成本与运维 |")
NEW_ROW = ("| 8 | 单机 + 本机回环 | 云上分布式（K8s/队列/DB/对象存储） "
           "| 多人同时用会冲突，不能横向扩 | 团队 > 2 人 + 有专职运维 + 有稳定产量摊薄 |")

# 经济账块（旧的一笔账 → 新的三笔账）
NEW_BLOCK = [
    "## 三、决策 8 的三笔账（为什么漫剧公司不上云）",
    "",
    "**① 存储：视频资产增长太快**　实测一集整章目录 **1,258 MB**（含中间产物；"
    "只留必需品是 438 MB），月产 6 部的 3 人团队一年 **7.3 TB**。"
    "本机 8 TB 硬盘 ¥1,000 够 1.1 年（折 ¥76/月）；云按月计费 + 每部 36 GB 出流量，"
    "一年几千到上万且越滚越大。**关键差别不是单价，是云上「删旧数据省钱」要靠人管；"
    "没有运维就不会删，账单只会涨。**",
    "",
    "**② 运维：没有专职运维，故障全落在技术负责人身上**　单机出问题最多本机重启；"
    "分布式要查网络/容器/队列/数据库，排查面翻几倍。小公司这块没有预算，只能由人扛。",
    "",
    "**③ 安全：没团队就别暴露公网（这条最致命）**　上公网要暴露 API Key"
    "（出图 ¥0.20、视频最高 ¥4.02，被刷就是纯亏）、未上线剧本原稿、成片版权素材、"
    "客户数据。没有安全团队时这些敞口没人巡检、没人打补丁、没人看日志。"
    "所以本项目默认就是**减少暴露面**：监听 `127.0.0.1`、Key 只存 `.env` 且接口"
    "从不返回也从不写入、附带权限收紧脚本、CSRF 同源校验 + 安全响应头。"
    "**在「没人做安全」的前提下，减少暴露面比加防护更有效。**",
    "",
    "> **结论**：漫剧公司不上云，根因不是「云不好」，是「**视频资产体量 × 无人运维 × "
    "无人做安全**」三件事叠加。转云的前提不是技术够不够，是有没有人管存储、扛故障、守安全。",
]


def rebuild_block(text):
    """把「决策 8 的账」整段替换成三笔账。找不到就返回 None。"""
    start_marker = "**决策 8 的账"
    end_marker = "## 四、"
    i = text.find(start_marker)
    j = text.find(end_marker, i) if i >= 0 else -1
    if i < 0 or j < 0:
        return None
    head = text[:i]
    # 去掉旧标题「### ...」或空行残留
    head = head.rstrip()
    if head.endswith("---"):
        head = head[:-3].rstrip()
    return head + "\n\n---\n\n" + "\n".join(NEW_BLOCK) + "\n\n---\n\n" + text[j:]


def fix_md(p):
    t = p.read_text(encoding="utf-8")
    n = 0
    if OLD_ROW in t:
        t = t.replace(OLD_ROW, NEW_ROW, 1)
        n += 1
    if "我们不上云的三笔账" not in t and "决策 8 的三笔账" not in t:
        nt = rebuild_block(t)
        if nt:
            t = nt
            n += 1
    p.write_bytes(t.replace(chr(13), "").encode("utf-8"))
    return n


def main():
    if not MD.exists():
        print("  ❌ 找不到 %s" % MD.name)
        return 1
    n = fix_md(MD)
    print("  %-30s %d 处" % (MD.name, n))

    # 复查
    t = MD.read_text(encoding="utf-8")
    print()
    print("  复查:")
    for key, label in (
        ("三笔账", "标题改成三笔账"),
        ("7.3 TB", "存储账有实测数字"),
        ("无人运维", "运维账在"),
        ("减少暴露面比加防护更有效", "安全账在"),
        ("视频资产体量", "结论三要素在"),
    ):
        print("    %s %s" % ("✅" if key in t else "❌", label))
    for bad in ("固定成本压过变动成本", "8 TB 硬盘 ¥1,000 一次性，五年不花钱"):
        if bad in t:
            print("    ⚠️ 仍有旧说法: %s" % bad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
