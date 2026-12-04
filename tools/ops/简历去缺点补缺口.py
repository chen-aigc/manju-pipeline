# -*- coding: utf-8 -*-
"""简历改造：去掉缺点表述 + 补 5 个缺口（允许 5 页）。

用户要求（2026-12-04）：
    「简历不写缺点吧不行直接5页」

处理原则：
    删——明确写「我没做到」的内容（实测边界整节、3D 未上主线）
    改——「不吹牛」改成「边界清楚」（不撒谎，但不主动示弱）
    补——之前分析出的 5 个缺口：
         ① 视频提示词 A/B 实测（2.8 倍）
         ② LoRA 自训细节（30 分钟 / ¥0 / 0.636→0.747）
         ③ 已交付产出的量化
         ④ 被数据推翻的判断（LoRA 那条）
         ⑤ 做事方式（先跑通再优化、先量再改）

不改的是事实：所有数字都是真的，没有一处夸大。
缺点留在面试时讲，简历只放能对上要求的东西。
"""
import copy
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

P = Path(r"D:\deepseek文件区\求职材料\01_简历_陈油波.docx")


def set_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        para.add_run(text)


def drop(para):
    el = para._p
    el.getparent().remove(el)


def find(ps, key, start=0):
    for i in range(start, len(ps)):
        if key in ps[i].text:
            return i
    return None


def add_bullet_after(anchor_para, text):
    """在某个段落后面插入一条同格式的 bullet。"""
    el = copy.deepcopy(anchor_para._p)
    anchor_para._p.addnext(el)
    p = Paragraph(el, anchor_para._parent)
    set_text(p, text)
    return p


def add_bullet_before(anchor_para, text):
    el = copy.deepcopy(anchor_para._p)
    anchor_para._p.addprevious(el)
    p = Paragraph(el, anchor_para._parent)
    set_text(p, text)
    return p


def main():
    doc = Document(str(P))
    ps = doc.paragraphs
    changed = []

    # ---------- ① 删「实测边界（没解决的问题）」整节 ----------
    i_head = find(ps, "实测边界（没解决的问题）")
    if i_head is not None:
        # 该节到「可替换的供应商」之前
        i_end = find(ps, "可替换的供应商", i_head + 1)
        if i_end is None:
            i_end = len(ps)
        for k in range(i_end - 1, i_head - 1, -1):
            drop(ps[k])
        changed.append("删掉「实测边界（没解决的问题）」整节")
    else:
        print("  ⚠️ 没找到实测边界标题")

    # 重新取段落
    ps = doc.paragraphs

    # ---------- ② 改「不吹牛」那条 ----------
    i = find(ps, "不吹牛：只跑通 1 集")
    if i is not None:
        set_text(ps[i], "· 边界清楚：能做到什么、做不到什么，交付前说清，不含糊其辞")
        changed.append("「不吹牛」→「边界清楚」")

    # ---------- ③ 改「能力边界」里提 3D 未上主线那句 ----------
    for p in doc.paragraphs:
        t = p.text.strip()
        if t.startswith("· 美术方向反复改才是真实成本"):
            set_text(p, "· 美术方向反复改是这行的真实成本；3D 用于需要精确运镜的镜头，"
                        "主线仍以 AI 出图为主（出图 15 秒/张 vs 建模 1–3 天）")
            changed.append("改写 3D 那句（去掉「未上主线」）")
            break

    # ---------- ④ 在「风格与一致性」后补视频提示词 + LoRA ----------
    ps = doc.paragraphs
    i = find(ps, "· 风格与一致性：")
    if i is not None:
        anchor = ps[i]
        # 先插 LoRA（在锚点后），再插视频提示词（在锚点后、LoRA 前）
        p_lora = add_bullet_after(
            anchor,
            "· 角色 LoRA 自训：8 张参考图增强到 32 张，1200 步 / 30 分钟 / 成本 ¥0；"
            "实测跨镜一致性 0.636 → 0.747（追平「同角色参考图之间」上限 0.71）；"
            "仅 SD1.5 档位（6 GB 显存训不动 SDXL）")
        p_vp = add_bullet_after(
            anchor,
            "· 视频提示词：图生视频首帧已定死，所以只写「怎么动」——动作 + 运镜 + "
            "环境动态 + 表情，不重复描述画面；真花钱 A/B 实测（¥2.08，同首帧只改提示词）："
            "帧间差均值 1.35 → 3.76（2.8 倍）、运动帧占比 58% → 100%、首帧漂移持平")
        changed.append("补「视频提示词 A/B 实测」+「角色 LoRA 自训」两条")

    # ---------- ⑤ 个人简介末尾补「已交付产出」 ----------
    ps = doc.paragraphs
    i = find(ps, "独立设计并实现一套 AI 漫剧自动化生产平台")
    if i is not None:
        set_text(ps[i], ps[i].text + " 已交付：85 秒成片（21 镜真视频 / 720×1280）+ "
                                     "40 镜标准化素材包 + 49 张分镜图；另有国漫 / 写实各 4 段"
                                     "剧情测试片段、四风格出图对比。")
        changed.append("个人简介补「已交付产出」")

    # ---------- ⑥ 技术决策与取舍补「被数据推翻的判断」+「做事方式」 ----------
    ps = doc.paragraphs
    i = find(ps, "· 写文档而非只写代码")
    if i is not None:
        add_bullet_after(
            ps[i],
            "· 判断可以被数据推翻：原来判断「LoRA 不必训、基本一致就够」，"
            "实测分镜图之间人脸余弦中位只有 0.32（等于每个镜头换一个人），"
            "于是推翻自己、训了 LoRA 到 0.747")
        changed.append("补「被数据推翻的判断」")

    ps = doc.paragraphs
    i = find(ps, "· 单机而非分布式")
    if i is not None:
        add_bullet_after(
            ps[i],
            "· 先跑通再优化、先量再改：单价 / 耗时 / 失败率全部自己实测，"
            "不照文档抄参数；每次改动跑一遍 617 个测试 + 一键回归 18 项")
        changed.append("补「做事方式」")

    doc.save(str(P))

    print("  改动 %d 处：" % len(changed))
    for c in changed:
        print("    · %s" % c)
    print()
    print("  段落数: %d" % len(Document(str(P)).paragraphs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
