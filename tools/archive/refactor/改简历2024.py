# -*- coding: utf-8 -*-
"""改简历：更新数量、项目状态、加新能力。

改动：
    1. 42 个 Provider (7 类) → 47 个 (9 类)
    2. 110 个 API → 123 个
    3. 15 个页面 → 17 个
    4. 项目状态：占位验证 → 真实产出成片
    5. 核心技能加：用量审计、画风治理
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def replace_in_para(idx, old, new, required=True):
    """在指定段落里替换文字（保留格式）。"""
    para = doc.paragraphs[idx]
    full = para.text

    if old not in full:
        if required:
            print("  ⚠️ 段落[%d] 找不到：%s" % (idx, old[:40]))
        return False

    if not para.runs:
        para.text = full.replace(old, new)
        return True

    # 尝试在单个 run 里替换
    for run in para.runs:
        if old in run.text:
            run.text = run.text.replace(old, new)
            return True

    # 跨 run：合并后重建
    new_full = full.replace(old, new)
    for i, run in enumerate(para.runs):
        run.text = new_full if i == 0 else ""

    return True


print("=" * 74)
print("改简历")
print("=" * 74)
print()

# ================================================================
# 1. 个人简介（[4]）
# ================================================================
print("[1] 个人简介")

replace_in_para(4, "42 个可替换的 AI Provider（7 类能力）",
                "47 个可替换的 AI Provider（9 类能力）")
replace_in_para(4, "110 个 API 端点", "123 个 API 端点")
replace_in_para(4, "15 个管理页面", "17 个管理页面")
replace_in_para(4, "代码约 2.4 万行", "代码约 2.6 万行")
print("  ✅ 已更新")
print()

# ================================================================
# 2. 核心技能（[6]）
# ================================================================
print("[2] 核心技能 - 管线架构")

replace_in_para(6, "插件化 Provider 抽象（7 类能力 42 个实现统一签名）",
                "插件化 Provider 抽象（9 类能力 47 个实现统一签名）")
print("  ✅ 已更新")
print()

# ================================================================
# 3. 核心技能 - AI 能力集成（[12]）
# ================================================================
print("[3] AI 能力集成")

replace_in_para(12, "云端 API（火山方舟 Seedream / Seedance、可灵、通义万相）",
                "云端 API（火山方舟 Seedream 5.5 出图 / Seedance 2.5-flash "
                "图生视频、豆包语音合成 2.0、可灵、通义万相）")
print("  ✅ 已更新")
print()

# ================================================================
# 4. 技术栈（[13]）- 加 SQLite 用量库
# ================================================================
print("[4] 技术栈")

replace_in_para(13, "SQLite/JSON 持久化",
                "SQLite（含用量审计库，WAL 并发）/JSON 持久化")
print("  ✅ 已更新")
print()

# ================================================================
# 5. 架构设计（[17]）
# ================================================================
print("[5] 架构设计")

replace_in_para(17, "插件层抽象 7 类能力（剧本/图像/视频/语音/音乐/剪辑/日志）共 42 个实现（30 真实 + 12 占位）",
                "插件层抽象 9 类能力（剧本/图像/视频/语音/音乐/剪辑/日志/3D场景/电台）"
                "共 47 个实现（34 真实 + 13 占位）")
replace_in_para(17, "110 个 REST 端点和 15 个管理页面",
                "123 个 REST 端点和 17 个管理页面")
print("  ✅ 已更新")
print()

# ================================================================
# 6. 质量保障（[19]）
# ================================================================
print("[6] 质量保障")

replace_in_para(19, "自建 24 个测试脚本覆盖 110 个接口",
                "自建 24 个测试脚本覆盖 123 个接口")
print("  ✅ 已更新")
print()

# ================================================================
# 7. 项目状态（[23]）← 最关键
# ================================================================
print("[7] 项目状态（关键改动）")

para = doc.paragraphs[23]
old_text = para.text
new_text = (
    "· 项目状态：管线已完成端到端真实产出——接入火山方舟 Seedream 5.5"
    "（文生图，¥0.20/张）、Seedance 2.5-flash（首帧图生视频，约 ¥1.0/秒）、"
    "豆包语音合成 2.0（4.5 元/万字符），产出《断剑月白》第一章 21 个镜头的"
    "全部图文素材、18 句带情绪的中文配音、85 秒成片，单集成本精确到分并落库。"
    "累计调用云端 API 百余次，实测出图 ~15 秒/张、4 秒视频 ~80 秒，"
    "并据此校准了预算模型。模型行为中的不确定性（同一 seed 不可复现、"
    "双人互动镜头手部结构易崩坏、情绪参数需显式传 scale 才生效）"
    "均通过实测记录并写入素材库说明。"
)

if para.runs:
    for i, run in enumerate(para.runs):
        run.text = new_text if i == 0 else ""
else:
    para.text = new_text
print("  ✅ 已替换")
print("  旧:", old_text[:60], "...")
print("  新:", new_text[:60], "...")
print()

doc.save(str(P))
print("=" * 74)
print("✅ 简历已保存")
print("=" * 74)
