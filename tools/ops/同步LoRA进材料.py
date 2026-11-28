# -*- coding: utf-8 -*-
"""把「训了 LoRA」这件事同步进求职材料。

要改的地方（都是之前写「没训 LoRA」或「要训 LoRA」的）：
    01 简历          AI 能力集成那条要提到「自训角色 LoRA」
    04/面试问答      Q6 局限里「第二，没有训练 LoRA」要改成已训 + 实测数字
    07 复盘          7.2「没有训练过 LoRA」要改成「训了，但只在 SD1.5 上有效」
    08 功能清单      边界表里「跨镜锁脸要训 LoRA」要更新成已有方案
    09 效率对比      「跨镜锁脸要训 LoRA」→ 已训，实测相似度
    测试/代码数字    617 测试 / 839 断言 / 35,711 行

口径（都是实测，不吹）：
    LoRA 关闭 0.636 → 开启 0.747（管线真实调用，ArcFace vs 8 张参考图）
    训练成本：30 分钟 / RTX 3060 6GB / ¥0
    局限：只对 SD1.5 有效，SDXL 用不了；每换一个角色要重训一次
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

MAT = Path(r"D:\deepseek文件区\求职材料")
RES = Path(r"D:\deepseek文件区\resume")

# ---------------- 文本替换规则 ----------------
# (旧, 新) —— 长句优先，避免短串误伤
TEXT_PAIRS = [
    # 07 复盘：7.2 整节改写
    ("## 7.2 没有训练过 LoRA",
     "## 7.2 LoRA 只训了 SD1.5 一个角色"),
    ("**角色一致性只能做到「基本一致」，不是「完全一致」。**\n\n"
     "**知道怎么做，但没做。**",
     "**原来这里写的是「没做」。后来做了：训了月白角色 LoRA（SD1.5 / Counterfeit），**\n"
     "**1200 步 / 30 分钟 / RTX 3060 6GB / 成本 ¥0。通过管线真实调用实测：**\n"
     "**关闭 0.636 → 开启 0.747（ArcFace 对角色参考图），超过「同角色参考图之间」的 0.71。**\n\n"
     "**但只在 SD1.5 上有效：SDXL（Animagine）没有对应 LoRA，6 GB 显存也训不动 SDXL。**\n"
     "**所以是「特定档位下锁得住」，不是「所有档位都锁得住」。**"),
    # 07 决策 9
    ("## 决策 9：不做模型训练（不训 LoRA）",
     "## 决策 9：先不训 LoRA（后来推翻了）"),
    ("**LoRA 能做到「完全一致」，但对我的需求（漫剧）来说，「基本一致」够了。**",
     "**当时的判断是「基本一致够了」。后来实测跨镜换脸太明显（分镜图之间只有 0.32），**\n"
     "**这个判断被推翻了 —— 训了 LoRA，实测从 0.636 提到 0.747。**"),
    ("**如果将来要做 20 集以上的系列剧，角色必须完全一致，那时候 LoRA 是必选项。**",
     "**不过 LoRA 也带来新问题：换角色就要重训一次（30 分钟/角色）；**\n"
     "**SDXL 档位用不了。所以它是「有条件的一致」，不是免费的。**"),
    # 07 结语里的「四个不做」
    ("不做剪辑器、不做 3D、不做分布式、不做 LoRA——这四个「不做」让项目能在两个月内完成。",
     "不做剪辑器、不做 3D、不做分布式——这几个「不做」让项目能在两个月内完成。"
     "（LoRA 后来做了：跨镜换脸太影响观感，绕不过去。）"),
    # 09 效率对比
    ("跨镜锁脸（IP-Adapter 到极限，要训 LoRA）",
     "跨镜锁脸（IP-Adapter 到极限，训了角色 LoRA 才到 0.747）"),
    # 面试问答 Q6
    ("第二，没有训练 LoRA。角色一致性靠参考图，只能做到「大概像」，\n"
     "不是「完全一致」。要更准得训 LoRA，这块我还没做。",
     "第二，角色一致性只在 SD1.5 档位锁得住。我训了月白角色 LoRA，\n"
     "实测从 0.636 提到 0.747，基本追平「同角色参考图之间」的上限。\n"
     "但 SDXL 档位没有对应 LoRA，6 GB 显存也训不动 SDXL；\n"
     "而且换一个角色就要重训一次，30 分钟一个。"),
    # 简历 AI 能力集成
    ("本地推理（ComfyUI + SD1.5 + ControlNet + IP-Adapter + LoRA）",
     "本地推理（ComfyUI + SD1.5 + ControlNet + IP-Adapter + 自训角色 LoRA）"),
    # 数字同步
    ("602 个", "617 个"),
    ("819 断言", "839 断言"),
    ("819 个断言", "839 个断言"),
    ("35,596 行", "35,711 行"),
    ("32 文件 / 819", "33 文件 / 839"),
]


def fix_text(t):
    n = 0
    for old, new in TEXT_PAIRS:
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
