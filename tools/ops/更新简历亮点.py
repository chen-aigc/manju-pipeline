# -*- coding: utf-8 -*-
"""给 01 简历补今天的两条技术亮点，并把安全那条更新到最新。

改什么：
    1. 「· 安全工程」那条追加 CSRF / 安全响应头 / 密钥边界 / .env 权限
    2. 新增一条「· 提示词工程分级」—— 分镜 17 个字段，图片和视频各用一套
       拼装策略（这是今天最有技术含量的一件事，也是面试能聊深的点）

为什么用「追加/插入」而不是重新生成简历：
    01 简历是手工调过排版（分页、字号、行距）的交付物，重新生成风险大。
    这里只在既有段落上追加文字、并在指定位置插入一段，格式从邻居段落复制。
"""
import copy
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\01_简历_chen-aigc.docx")


def find(doc, prefix):
    for para in doc.paragraphs:
        if para.text.strip().startswith(prefix):
            return para
    return None


def clone_para(after_para, text):
    """在 after_para 之前插一段，格式（样式/字体/缩进）从它复制。"""
    new_p = after_para.insert_paragraph_before()
    # 复制段落属性
    new_p._p.insert(0, copy.deepcopy(after_para._p.pPr)) if after_para._p.pPr is not None else None
    new_p.style = after_para.style
    run = new_p.add_run(text)
    if after_para.runs:
        src = after_para.runs[0]
        run.font.name = src.font.name
        run.font.size = src.font.size
        run.font.bold = src.font.bold
    return new_p


def main():
    doc = Document(str(P))
    joined = "\n".join(p.text for p in doc.paragraphs)

    # ---- 1. 安全工程那条追加 ----
    sec = find(doc, "· 安全工程")
    if sec is None:
        print("  ❌ 找不到「· 安全工程」那条")
        return 1
    if "CSRF" not in sec.text:
        add = ("；CSRF 同源校验（外站 Origin 一律 403）+ 安全响应头"
               "（X-Frame-Options / nosniff / CSP）；密钥只存 .env、"
               "接口从不返回也从不写入，改密钥须改文件+重启")
        # 追加到最后一段 run，保持原格式
        if sec.runs:
            sec.runs[-1].text = sec.runs[-1].text + add
        else:
            sec.add_run(add)
        print("  ✅ 安全工程那条已追加 CSRF / 安全头 / 密钥边界")
    else:
        print("  安全那条已经补过")

    # ---- 2. 插入提示词分级那条 ----
    if "提示词工程分级" in joined:
        print("  提示词那条已存在")
    else:
        anchor = find(doc, "· 前端重构") or find(doc, "· 技术栈")
        if anchor is None:
            print("  ❌ 找不到插入锚点")
            return 1
        text = ("· 提示词工程分级：分镜不是一句话而是 17 个结构化字段"
                "（动作/环境动态/运镜/景别/景深/表情/道具/人物/台词），"
                "图片与视频各用一套拼装策略——图片从零画出来要「风格+外观+构图+光线」，"
                "视频是图生视频、首帧已定死长相构图，只拼「怎么动」"
                "（动作+运镜+环境+表情+稳定性锚点），多塞静态描述会导致画面漂移；"
                "运镜映射表覆盖 8 种取值，仰视/俯视/过肩故意不写运镜以免破坏首帧构图")
        clone_para(anchor, text)
        print("  ✅ 已插入「提示词工程分级」")

    doc.save(str(P))
    return 0


if __name__ == "__main__":
    sys.exit(main())
