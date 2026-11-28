# -*- coding: utf-8 -*-
"""把「视频提示词 A/B 实测」结果同步进求职材料。

实测（2026-11-28，真实花钱 ¥2.08，模型 seedance-2-0-mini，4 秒 ×2）：
    同一张首帧图、同模型、同样 4 秒，只改提示词：
        A 旧（只有静态画面描述 101 字符）
        B 新（动作+运镜+环境+表情+稳定性锚点 293 字符）

    指标                A 旧      B 新      变化
    全画面帧间差均值      1.348    3.761    +2.41（2.8 倍）
    中心区帧间差均值      2.481    4.682    +2.20（1.9 倍）
    运动帧占比           58%      100%     +42pt
    首帧漂移             2.79     2.80     持平（没有变歪）

要改的地方：
    08 §5.10  补实测数字（原来只写了设计，没有验证数据）
    07 7.7    原标题「拼了但没接上」要改成「接上了，实测运动量 2.8 倍」
    01 简历   提示词工程分级那条补一句实测结论
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

MAT = Path(r"D:\deepseek文件区\求职材料")
RES = Path(r"D:\deepseek文件区\resume")

VERIFY_BLOCK = """
**A/B 实测（2026-11-28，真实花钱 ¥2.08，seedance-2-0-mini，4 秒 × 2 条）**：
同一张首帧图、同模型、同时长，**只改提示词**：

| 指标 | A 旧（101 字符静态描述） | B 新（293 字符，动作+运镜+环境+表情） | 变化 |
|---|---|---|---|
| 全画面帧间差（均值） | 1.348 | **3.761** | **+2.41（2.8 倍）** |
| 中心区帧间差（均值） | 2.481 | **4.682** | +2.20（1.9 倍） |
| 运动帧占比 | 58% | **100%** | +42 个百分点 |
| 首帧漂移（越小越稳） | 2.79 | 2.80 | 持平（没有变歪） |

结论：运动量翻倍、每一帧都在动，且没有引入画面漂移 —— 说明这次改的是关键路径，
不是换个说法。抽帧对比图能看到 B 组有明显的推镜和人物动作，A 组几乎是静帧。
"""


def fix_text(t):
    n = 0
    pairs = [
        # 08 §5.10 末尾补实测
        ("- 单镜时长可配（引擎支持 12/15/30 秒，默认压到 8 秒是成本红线："
         "¥1.51/秒时 15 秒 = ¥22.65 一条）",
         "- 单镜时长可配（引擎支持 12/15/30 秒，默认压到 8 秒是成本红线："
         "¥1.51/秒时 15 秒 = ¥22.65 一条）\n" + VERIFY_BLOCK),
        # 07 7.7 标题
        ("## 7.7 视频提示词「拼了但没接上」",
         "## 7.7 视频提示词「拼了但没接上」（后来接上了，实测 2.8 倍）"),
    ]
    for old, new in pairs:
        if old and old in t:
            n += t.count(old)
            t = t.replace(old, new)
    return t, n


def fix_md(p):
    t = p.read_text(encoding="utf-8")
    t2, n = fix_text(t)
    if n:
        p.write_bytes(t2.replace(chr(13), "").encode("utf-8"))
    return n


def fix_docx(p):
    doc = Document(str(p))
    n = 0

    def h(para):
        nonlocal n
        fx, k = fix_text(para.text)
        if k and para.runs:
            para.runs[0].text = fx
            for r in para.runs[1:]:
                r.text = ""
            n += k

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
    targets = []
    for d in (MAT, RES):
        for f in d.iterdir():
            if f.is_file() and f.suffix.lower() in (".md", ".docx") \
                    and not f.name.startswith("_"):
                targets.append(f)

    total = 0
    for f in sorted(targets):
        try:
            n = fix_md(f) if f.suffix.lower() == ".md" else fix_docx(f)
        except Exception as exc:  # noqa: BLE001
            print("  ⚠️ %s: %r" % (f.name, exc))
            continue
        if n:
            print("  %-34s %2d 处" % (f.name, n))
            total += n
    print("  合计 %d 处" % total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
