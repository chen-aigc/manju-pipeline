# -*- coding: utf-8 -*-
"""把 01 简历「核心技能」重排成架构思维领起 + 补一条「失败设计」。

⚠️ 上一版把简历搞坏了的教训（必须写下来）：
    第一版脚本对**全文 74 条 bullet** 都做了重排（`[p for p in doc.paragraphs
    if p.text.startswith('· ')]`），然后用 addnext 依次串联。
    结果：核心技能、项目经验、企业 IT 三个章节的 bullet 被拼成了一大块，
    「项目经验」「AI 漫剧自动化生产平台」这些标题被挤到后面，
    章节结构直接毁了。

    正确做法：**先定位章节边界**（「核心技能」标题 → 「项目经验」标题之间），
    只动这个范围内的段落，其它章节一个字都不碰。

改动内容：
    1. 首条「管线架构」改写成「架构分层」——从罗列功能改成讲架构决策
    2. 新增第 2 条「失败设计」——这是最强的架构思想（不信任生成结果 + 不中断整集）
    3. 17 条按「架构 → 成本 → 应用层 → 兜底 → 底层实现」重排
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

P = Path(r"D:\deepseek文件区\求职材料\01_简历_chen-aigc.docx")

# 重排顺序（只对这些小标题生效，按关键字包含匹配）
ORDER = [
    "管线架构",
    "失败设计",          # 新插入
    "成本与资源",
    "提示词工程分级",
    "风格与一致性",
    "可追溯与可回滚",
    "人工与 AI 协同",
    "记忆架构",
    "多 Agent 博弈",
    "AI 能力集成",
    "素材交付",
    "多进程一致性",
    "并发与调度",
    "安全工程",
    "用量审计",
    "容器化交付",
    "前端重构",
    "技术栈",
]

NEW_FIRST = (
    "· 架构分层：把「剧本→分镜→出图→出视频→配音→配乐→剪辑」七阶段异构链"
    "拆成插件层 / 核心层 / 服务层——插件层统一 Provider 签名（10 类能力 54 个实现，"
    "换供应商从改 3 天代码降到注册 1 个文件）、核心层负责任务编排 / 状态机 / 成本 / 版本、"
    "服务层只负责收请求与返回。每层可单独替换、单独测试、单独回滚"
)

NEW_SECOND = (
    "· 失败设计：AI 产物一律「先校验再采纳」——可解码性 / 尺寸 / 体积 / 静音 / "
    "切头 / 纹理方差，不合格写进人工待办队列而不是抛错中断流水线"
    "（40 镜坏 1 个不该让整集停下）；配合断点续跑与降级兜底，"
    "把「模型不稳定」写进架构前提，而不是当异常处理"
)


def head_of(text):
    t = text.strip()
    if not t.startswith("·"):
        return ""
    body = t[1:].strip()
    idx = body.find("：")
    return body[:idx].strip() if idx > 0 else body[:12]


def set_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        run = para.add_run(text)
        run.font.name = "微软雅黑"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(9)


def main():
    doc = Document(str(P))
    ps = doc.paragraphs

    joined = "\n".join(p.text for p in ps)
    if "架构分层：把「剧本" in joined:
        print("  已经重排过，跳过")
        return 0

    # ---- 只取「核心技能」标题到「项目经验」标题之间的段落 ----
    i_skill = next((i for i, p in enumerate(ps)
                    if p.text.strip() == "核心技能"), None)
    i_proj = next((i for i, p in enumerate(ps)
                   if p.text.strip().startswith("项目经验")), None)
    if i_skill is None or i_proj is None or i_proj <= i_skill:
        print("  ❌ 找不到章节边界（核心技能=%s 项目经验=%s）" % (i_skill, i_proj))
        return 1

    block = [p for p in ps[i_skill + 1:i_proj]
             if p.text.strip().startswith("· ")]
    print("  核心技能 bullet: %d 条（%d~%d 段之间）"
          % (len(block), i_skill, i_proj))
    if len(block) < 10:
        print("  ❌ bullet 太少，边界可能不对")
        return 1

    before_count = len(doc.paragraphs)

    # ---- 重排（只在这批里）----
    by_head = {}
    for p in block:
        by_head.setdefault(head_of(p.text), p)

    ordered = []
    used = set()
    for key in ORDER:
        for h, p in by_head.items():
            if h in used:
                continue
            if key.replace(" ", "") in h.replace(" ", ""):
                ordered.append(p)
                used.add(h)
                break
    for p in block:                       # 没匹配上的按原顺序追加
        h = head_of(p.text)
        if h not in used:
            ordered.append(p)
            used.add(h)
    print("  重排后: %d 条" % len(ordered))

    # ---- 改写首条 + 插「失败设计」----
    first = ordered[0]
    set_text(first, NEW_FIRST)
    newp = first.insert_paragraph_before()
    first._p.addnext(newp._p)             # 挪到 first 之后
    set_text(newp, NEW_SECOND)
    ordered.insert(1, newp)

    # ---- 按新顺序串起来（只在块内）----
    anchor = ordered[0]._p
    for p in ordered[1:]:
        anchor.addnext(p._p)
        anchor = p._p

    doc.save(str(P))

    # ---- 校验：段落数只应 +1，且三个章节标题都还在 ----
    doc2 = Document(str(P))
    ps2 = doc2.paragraphs
    titles = [p.text.strip() for p in ps2
              if p.text.strip() in ("个人简介", "核心技能", "项目经验")]
    ok_count = len(ps2) == before_count + 1
    ok_titles = titles == ["个人简介", "核心技能", "项目经验"]
    print()
    print("  段落数: %d → %d（预期 +1）%s"
          % (before_count, len(ps2), "✅" if ok_count else "❌"))
    print("  章节标题: %s %s" % (titles, "✅" if ok_titles else "❌"))
    print("  项目经验后续有项目名: %s"
          % ("✅" if any("AI 漫剧自动化生产平台" in p.text for p in ps2) else "❌"))
    print()
    print("  核心技能新顺序:")
    n = 0
    for p in ps2:
        t = p.text.strip()
        if t.startswith("· "):
            n += 1
            print("    %2d  %s" % (n, head_of(t)))
            if n >= 18:
                break
    return 0 if (ok_count and ok_titles) else 1


if __name__ == "__main__":
    sys.exit(main())
