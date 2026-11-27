# -*- coding: utf-8 -*-
"""再压：精简「风格与一致性」和「AI 能力集成」。"""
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


idx = {}
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t.startswith('· 风格与一致性'):
        idx['style'] = i
    elif t.startswith('· AI 能力集成'):
        idx['ai'] = i
    elif t.startswith('· 架构设计'):
        idx['arch'] = i
    elif t.startswith('· 关键设计决策'):
        idx['dec'] = i

print("定位：", idx)
print()

NEW = {
    'style': ("· 风格与一致性：全局画风后缀自动注入所有出图 prompt；"
              "剧本声明场景色调（色温/光线），出图时自动拼接，消除同场景色温突变；"
              "首跑为每个角色生成定妆照并缓存，每镜自动带参考图（支持多角色多图），"
              "解决跨镜服装/脸不一致；出图后算指纹找离群镜头，可选自动重做"),
    'ai': ("· AI 能力集成：本地推理（ComfyUI + SD1.5 + ControlNet + IP-Adapter "
           "+ LoRA）；云端 API（火山方舟 Seedream 5.5 出图 / Seedance 2.5-flash "
           "图生视频、豆包语音 2.0、可灵、通义万相）；大模型结构化输出"
           "（JSON Schema 约束 + 截断自动修复）"),
    'arch': ("· 架构设计：按「插件层 / 核心层 / 服务层」三层拆分：插件层抽象 9 类"
             "能力共 47 个实现（34 真实 + 13 占位），统一输入输出签名，换供应商只需"
             "注册新插件；核心层负责任务编排、状态机、成本记账、版本管理与一致性"
             "校验；服务层提供 122 个 REST 端点和 18 个管理页面"),
}

for key, text in NEW.items():
    if key in idx:
        old_len = len(doc.paragraphs[idx[key]].text)
        set_text(doc.paragraphs[idx[key]], text)
        print("✅ %s  %d → %d 字" % (key, old_len, len(text)))

doc.save(str(P))
print()
print("✅ 已保存")
