# -*- coding: utf-8 -*-
"""压回 2 页：精简自我评价和几个长段落。"""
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


# 找目标段落
idx = {}
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t.startswith('· 偏架构而非功能'):
        idx['eval1'] = i
    elif t.startswith('· 有验证习惯'):
        idx['eval2'] = i
    elif t.startswith('· 能诚实评估边界'):
        idx['eval3'] = i
    elif t.startswith('· 安全实战经历'):
        idx['eval4'] = i
    elif t.startswith('· 问题与方案'):
        idx['it1'] = i
    elif t.startswith('· 以自身系统为被测对象'):
        idx['it4'] = i

print("定位：", idx)
print()

# 自我评价 4 条全部精简
NEW = {
    'eval1': ("· 偏架构而非功能：面对需求先问「失败了会怎样、能不能回退、钱花在哪」，"
              "再动手写功能。回收站、回滚校验、成本记账都不是需求方要求的，"
              "是开发中撞到问题后补上的。"),
    'eval2': ("· 有验证习惯：不轻信「看起来能跑」。122 个接口、并发场景、安全边界"
              "都写了脚本实测，因此发现并修复 14 个缺陷——包括自己引入的。"),
    'eval3': ("· 能诚实评估边界：清楚项目验证到什么程度、哪些部分只有架构没有真实数据"
              "支撑，不做超出实际的表述。"),
    'eval4': ("· 安全实战：曾对一起真实木马感染事件做完整处置——证据固定、样本分析、"
              "C2 域名封堵（78 个）、材料提交杀毒厂商、产出事件报告。"
              "对「系统被攻破后长什么样」有一手认知，直接影响了我把回滚、"
              "确认令牌、软删除做进漫剧平台的决策。"),
}

for key, text in NEW.items():
    if key in idx:
        set_text(doc.paragraphs[idx[key]], text)
        print("✅ %s 精简（%d → %d 字）"
              % (key, len(doc.paragraphs[idx[key]].text), len(text)))

# IT 监控的两条也略缩
if 'it1' in idx:
    T = ("· 问题与方案：中小企业网络断线、设备离线时通常无人知晓，平均滞后数小时。"
         "独立开发并上线一套监控系统（Flask + MySQL + Nginx + 阿里云），"
         "含 Web 端与安卓 App 双端，支持实机演示。")
    set_text(doc.paragraphs[idx['it1']], T)
    print("✅ IT 问题与方案 精简")

if 'it4' in idx:
    T = ("· 以自身系统为被测对象完成一轮完整测试：32 条用例覆盖 6 个模块、"
         "22 条 pytest 接口自动化脚本、pytest-html 可视化报告；"
         "通过分析会话机制自行签发 session cookie 绕过登录，"
         "定位并修复越权、CSRF、存储型 XSS 三个安全缺陷，全部回归关闭。")
    set_text(doc.paragraphs[idx['it4']], T)
    print("✅ IT 测试 精简")

doc.save(str(P))
print()
print("✅ 已保存")
