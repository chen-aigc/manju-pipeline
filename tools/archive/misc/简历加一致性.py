# -*- coding: utf-8 -*-
"""改简历：加今天新增的能力（一致性体系）+ 实测边界。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def set_text(para, text):
    if para.runs:
        b = para.runs[0].bold
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
            run.bold = b
    else:
        para.text = text


# 定位
idx = {}
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t.startswith('· 画风治理'):
        idx['style'] = i
    elif t.startswith('· AI 能力集成'):
        idx['ai'] = i
    elif t.startswith('· 项目状态'):
        idx['status'] = i
    elif t.startswith('· 能诚实评估边界'):
        idx['eval3'] = i
    elif t.startswith('· 安全实战'):
        idx['eval4'] = i
    elif t.startswith('· 质量保障'):
        idx['qc'] = i

print("定位：", idx)
print()

# ================================================================
# 1. 画风治理 → 扩展成「风格与一致性」
# ================================================================
if 'style' in idx:
    TEXT = (
        "· 风格与一致性：① 全局画风后缀（5 预设 + 自定义）自动注入所有出图 "
        "prompt；② 场景色调约束——剧本声明每个场景的色温/光线，出图时自动"
        "拼接，消除同场景不同镜的色温突变；③ 角色定妆照自动生成——首跑时为"
        "每个角色生成定妆照并缓存，后续每镜自动带参考图（支持多角色多图），"
        "解决跨镜服装/脸不一致；④ 一致性巡检——出图后算指纹找离群镜头，"
        "可选用定妆照自动重做"
    )
    set_text(doc.paragraphs[idx['style']], TEXT)
    print("✅ 画风治理 → 风格与一致性")

# ================================================================
# 2. 项目状态 → 加实测边界
# ================================================================
if 'status' in idx:
    TEXT = (
        "· 项目状态：已完成端到端真实产出——Seedream 5.5 出图（实测 15.2 秒/张）、"
        "Seedance 2.5-flash 图生视频（实测 80.5 秒/段，87,300 tokens ≈ ¥4.02）、"
        "豆包语音 2.0 配音（实测 1.2 秒/句），产出 21 镜图文素材、18 句带情绪配音"
        "与 85 秒成片并落库计量。同时实测出 10 条模型硬限制并写进设计："
        "种子不可复现（锁角色只能靠参考图）、写实度到照片级会被图生视频以"
        "「检测到真实人像」拒绝、双人互动镜头手部崩坏率 43%（改局部特写后归零）、"
        "API 静默忽略参数是常态（须查 usage 字段确认）"
    )
    set_text(doc.paragraphs[idx['status']], TEXT)
    print("✅ 项目状态 → 加实测边界")

# ================================================================
# 3. 自我评价 → 强化「验证习惯」
# ================================================================
if 'eval3' in idx:
    TEXT = (
        "· 能诚实评估边界：清楚项目验证到什么程度、哪些部分只有架构没有真实数据"
        "支撑。把「实测撞到的模型限制」单独整理成文档（10 条，含种子不可复现、"
        "写实度隐私阈值、双人手部崩坏率），而不是只写顺利的部分。"
    )
    set_text(doc.paragraphs[idx['eval3']], TEXT)
    print("✅ 自我评价 → 强化诚实边界")

doc.save(str(P))
print()
print("✅ 已保存")
