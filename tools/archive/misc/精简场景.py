# -*- coding: utf-8 -*-
"""精简场景四、五，给自评腾空间。"""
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
    if t.startswith('· 场景四'):
        idx['s4'] = i
    elif t.startswith('· 场景五'):
        idx['s5'] = i
    elif t.startswith('· 素材交付'):
        idx['del'] = i
    elif t.startswith('· 人工与 AI 协同'):
        idx['human'] = i

print("定位：", idx)
print()

NEW = {
    's4': ("· 场景四 · 同一角色跨镜换了衣服：每镜独立跑 prompt，同一「青年剑客」"
           "在三镜里分别是浅蓝长袍 / 深红披风 / 深蓝长袍——prompt 只写了角色名"
           "没写外形。改成两层保障：剧本新增 character_profiles 存外形；"
           "首跑为每个角色生成定妆照并缓存，之后每镜自动作为参考图传入。"
           "追加成本每角色 ¥0.20 一次"),
    's5': ("· 场景五 · 交付环节靠人理文件：40 图 + 21 段视频 + 18 句配音手工整理"
           "成能交给剪辑师的状态要半小时，且每次命名不一致。做成导出模块："
           "自动扫描多版本目录，按镜号归档到六个标准子目录，生成 manifest.json、"
           "timeline.csv、SRT、说明文档和自检清单，打包 zip。"
           "40 镜 221 MB 导出耗时 7.6 秒"),
    'del': ("· 素材交付：一键导出标准化素材包（分镜图 / 视频 / 配音 / 字幕 / "
            "时间轴 + manifest.json + timeline.csv + 说明文档 + 自检清单），"
            "可直接交给外部剪辑团队在剪映/PR 使用"),
    'human': ("· 人工与 AI 协同：人工素材（图/视频/配音）优先于 AI 生成，支持按"
              "后缀自动分类、智能命名识别（shot_01 / 第1镜 / 镜1 / s01_02 等）、"
              "认不出时进待确认队列并给相似度推荐；人工图自动登记为角色定妆照"),
}

for key, text in NEW.items():
    if key in idx:
        old = len(doc.paragraphs[idx[key]].text)
        set_text(doc.paragraphs[idx[key]], text)
        print("✅ %s  %d → %d 字" % (key, old, len(text)))

doc.save(str(P))
print()
print("✅ 已保存")
