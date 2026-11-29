# -*- coding: utf-8 -*-
"""按「小公司用不起云 + 没有运维安全团队」重写决策 8（不做分布式）。

原来的写法：
    决策 8｜单机不分布式｜否决 K8s/队列/DB｜代价：两人同时用会冲突｜改：>2 人并发

问题：这个写法把它讲成「技术取舍」，落点在「我不能并发」。
实际理由更强：**小漫剧公司的经济结构决定了单机是最优解**，不是退让。

新写法要表达的三层：
    1. 云上分布式的固定成本 > 一集的变动成本（算给他看）
    2. 没有专职运维 → 线上故障成本落在技术负责人身上（隐性但最贵）
    3. 没有安全团队 → 暴露公网就是风险敞口；本机回环反而是更安全的默认

同时改 10 对比一页纸里对应的一行（如果存在）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

MAT = Path(r"D:\deepseek文件区\求职材料")

OLD_ROW = ("| 8 | 单机不分布式 | K8s / 队列 / DB | 两人同时用会冲突，不能横向扩 "
           "| >2 人并发或要并行跑多集 |")

NEW_ROW = ("| 8 | **单机 + 本机回环** | 云上分布式（K8s/队列/DB/对象存储） "
           "| 多人同时用会冲突，不能横向扩 | 团队 > 2 人且能承担云成本与运维时 |")

# 决策 8 后面补一段经济账（插在表格后、第三节前）
NEW_PARA = [
    "**决策 8 的账（为什么单机对小漫剧公司是最优解，不是退让）**",
    "① 固定成本压过变动成本：分布式底座的月固定开销（服务器 + K8s/队列 + 数据库 + "
    "对象存储 + 监控 + 域名证书）通常几百到几千元；而一集 40 镜的 API 变动成本才约 "
    "¥93 —— 固定成本比生产一集还贵，小公司一集一集地做，摊不薄。",
    "② 隐性成本最贵：没有专职运维，线上任何一次故障都得技术负责人自己半夜修。"
    "单机出问题最多是本机重启，分布式出问题要查网络、容器、队列、数据库 —— "
    "排查成本直接翻几倍。",
    "③ 安全面反而更小：没有安全团队时把服务暴露到公网就是风险敞口（key 泄露、被刷量、"
    "被扫）。本项目默认只监听 127.0.0.1、鉴权默认关闭单机自用 —— "
    "在「没人做安全」的前提下，减少暴露面比加防护更有效。",
    "结论：要转分布式的前提不是「技术够不够」，是「有没有人运维 + 能不能摊薄固定成本」。"
    "这两条不满足时，单机就是正确解。",
]

OLD_10_LINE = ("| **单机、无并发** | 两个人同时用会冲突，不能横向扩 |")
NEW_10_LINE = ("| **单机、无并发** | 目标客户云成本摊不薄 + 无专职运维/安全团队；"
               "两人同时用会冲突 |")


def fix_md(p):
    t = p.read_text(encoding="utf-8")
    n = 0
    if OLD_ROW in t:
        t = t.replace(OLD_ROW, NEW_ROW, 1)
        n += 1
    # 在「三、一个被数据推翻的判断」前插入经济账
    anchor = "## 三、一个被数据推翻的判断"
    if "决策 8 的账" not in t and anchor in t:
        block = "\n".join(NEW_PARA) + "\n\n---\n\n"
        t = t.replace(anchor, block + anchor, 1)
        n += 1
    if n:
        p.write_bytes(t.replace(chr(13), "").encode("utf-8"))
    return n


def fix_docx(p):
    doc = Document(str(p))
    n = 0

    def h(para):
        nonlocal n
        fx = para.text
        if OLD_ROW in fx:
            fx = fx.replace(OLD_ROW, NEW_ROW)
            n += 1
        if fx != para.text and para.runs:
            para.runs[0].text = fx
            for r in para.runs[1:]:
                r.text = ""

    for para in doc.paragraphs:
        h(para)
    for tb in doc.tables:
        for row in tb.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    h(para)
    if n:
        doc.save(str(p))
    return n


def main():
    for name in ("11_技术决策一页纸.md",):
        p = MAT / name
        if p.exists():
            print("  %-28s %d 处" % (name, fix_md(p)))

    p10 = MAT / "10_对比_漫剧公司流程.md"
    if p10.exists():
        t = p10.read_text(encoding="utf-8")
        if OLD_10_LINE in t:
            t = t.replace(OLD_10_LINE, NEW_10_LINE, 1)
            p10.write_bytes(t.replace(chr(13), "").encode("utf-8"))
            print("  %-28s 1 处" % p10.name)

    print()
    print("  md 改完，接下来要重新转 docx + pdf")
    return 0


if __name__ == "__main__":
    sys.exit(main())
