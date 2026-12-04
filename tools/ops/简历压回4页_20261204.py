# -*- coding: utf-8 -*-
"""把简历压回 4 页（第 5 页只有 8 行，空半页很难看）。

为什么不扩到 5 页：
    要补满第 5 页还差约 35 行，只能靠灌水（重复、废话），
    小公司老板翻 5 页没耐心，半空的最后一页比 4 页满更减分。

压哪儿（都是可合并的，不删信息）：
    1. 「可替换的供应商」小节 → 并进「技术栈」那条（省标题 + 1 行）
    2. 「成本模型」2 条 → 合成 1 条（省 1~2 行）
    3. 「部署与上手」2 条 → 合成 1 条（省 1~2 行）
    4. 「可现场演示」2 条 → 合并进「部署与上手」（省标题 + 1 行）
    5. 「能力边界」标题 + 1 条 → 并进「部署与上手」开头（省标题 + 1 行）

合计省下约 8~10 行，正好回到 4 页。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\01_简历_陈油波.docx")


def set_text(p, t):
    if p.runs:
        p.runs[0].text = t
        for r in p.runs[1:]:
            r.text = ""
    else:
        p.add_run(t)


def drop(p):
    el = p._p
    el.getparent().remove(el)


def main():
    doc = Document(str(P))
    ps = doc.paragraphs

    def idx(key, start=0):
        for i in range(start, len(ps)):
            if key in ps[i].text:
                return i
        return None

    # ---------- 1. 成本模型：2 条 → 1 条 ----------
    i = idx("· 出图 ¥0.20/张 × 40")
    if i is not None:
        set_text(ps[i],
                 "· 成本模型：出图 ¥0.20/张 × 40 = ¥8；视频 ¥4.02/4 秒 × 21 段 = ¥84；"
                 "配音 ¥4.5/万字 ≈ ¥0.45；一集约 ¥93（早期规格 ¥168），全动态约 ¥168。"
                 "人工外包 4.5 小时 × ¥60 = ¥438。视频占成本 95% —— "
                 "所以只给该动的镜做动态是省钱关键")
        # 删掉下一条「视频占成本 95%」
        if i + 1 < len(ps) and ps[i + 1].text.strip().startswith("· 视频占成本 95%"):
            drop(ps[i + 1])
        print("  ✅ 成本模型 2 条 → 1 条")

    # ---------- 2. 可替换的供应商：并进技术栈，删标题和小节 ----------
    ps = doc.paragraphs
    i_sup = idx("可替换的供应商（10 类能力")
    if i_sup is not None:
        bullet = None
        if i_sup + 1 < len(ps) and ps[i_sup + 1].text.strip().startswith("·"):
            bullet = ps[i_sup + 1]
        i_stack = idx("· 技术栈：")
        if bullet is not None and i_stack is not None:
            set_text(ps[i_stack], ps[i_stack].text.rstrip() +
                     "；换供应商只注册一个文件、业务代码 0 行改动"
                     "（已接剧本 9 / 出图 4 / 视频 5 / 配音 4 家）")
            drop(bullet)
            drop(ps[i_sup])
            print("  ✅ 供应商小节并入技术栈")

    # ---------- 3. 部署与上手 + 可现场演示 + 能力边界 → 合并成一节 ----------
    ps = doc.paragraphs
    i_dep = idx("部署与上手")
    i_demo = idx("可现场演示")
    i_bound = idx("能力边界")

    if i_dep is not None and i_demo is not None:
        # 把「可现场演示」标题改成「部署与演示」
        set_text(ps[i_demo], "部署与演示")
        # 删掉原来的「部署与上手」标题
        drop(ps[i_dep])
        ps = doc.paragraphs
        # 合并两条部署 bullet 成一条
        i = idx("· 一台普通办公电脑就够")
        if i is not None and i + 1 < len(ps) and ps[i + 1].text.strip().startswith("· mock 插件零成本"):
            set_text(ps[i],
                     "· 一台普通办公电脑就够，不需要显卡：出图 / 视频 / 配音全走云端 API，"
                     "本地只跑编排与 ffmpeg；Docker 镜像 633 MB 一条命令启动。"
                     "mock 插件零成本走通全链路（约 10 分钟、¥0），不填 key 也能先看效果；"
                     "想省 API 费可切本地 ComfyUI（需 8GB+ 显存），业务代码 0 改动")
            drop(ps[i + 1])
            print("  ✅ 部署 2 条 → 1 条，标题改为「部署与演示」")

    # ---------- 4. 能力边界：并成一条附在演示后面 ----------
    ps = doc.paragraphs
    i_bound = idx("能力边界")
    if i_bound is not None:
        # 找到它下面的 bullet
        j = i_bound + 1
        while j < len(ps) and not ps[j].text.strip().startswith("·"):
            j += 1
        if j < len(ps):
            set_text(ps[j],
                     "· 交付形态：输入 3000–8000 字小说 → 一集成片（1080p）+ 标准化素材包；"
                     "附加 3D 场景渲染（Blender）/ 电台节目 / 多 Agent 狼人杀沙盒")
            drop(ps[i_bound])
            print("  ✅ 能力边界并入一行（去掉标题）")

    doc.save(str(P))
    print()
    print("  段落数: %d" % len(Document(str(P)).paragraphs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
