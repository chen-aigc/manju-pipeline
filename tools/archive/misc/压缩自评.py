# -*- coding: utf-8 -*-
"""把自我评价压成 2 条。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))

paras = doc.paragraphs
body = None
targets = []
for p in paras:
    t = p.text.strip()
    if t.startswith('· 偏架构而非功能'):
        targets.append(p)
    elif t.startswith('· 有验证习惯'):
        targets.append(p)
    elif t.startswith('· 能诚实评估边界'):
        targets.append(p)
    elif t.startswith('· 安全实战'):
        targets.append(p)
    if targets:
        body = p._p.getparent()

print("找到 %d 条自评" % len(targets))

if len(targets) != 4:
    print("❌ 数量不对")
    sys.exit(1)

# 第 1 条：偏架构 + 验证习惯 合并
p1 = targets[0]
TEXT1 = ("· 先想失败再写功能：面对需求先问「失败了会怎样、能不能回退、钱花在哪」。"
         "回收站、回滚校验、成本记账都不是需求方要的，是撞到问题后补的。"
         "同时不轻信「看起来能跑」——122 个接口、并发场景、安全边界都写了脚本"
         "实测，因此发现并修复 14 个缺陷，包括自己引入的 3 个严重级"
         "（鉴权白名单过宽导致整个权限体系失效等）")
for r in p1.runs:
    r.text = ""
if p1.runs:
    p1.runs[0].text = TEXT1
else:
    p1.text = TEXT1

# 第 2 条：边界 + 安全实战 合并
p2 = targets[1]
TEXT2 = ("· 能诚实评估边界 + 有一线安全经验：把实测撞到的模型限制单独整理成文档"
         "（10 条，含种子不可复现、写实度隐私阈值、双人手部崩坏率），不只写顺利"
         "的部分。曾对一起真实木马感染事件做完整处置——证据固定、样本分析、"
         "C2 域名封堵（78 个）、材料提交杀毒厂商、产出事件报告，"
         "对「系统被攻破后什么样」有一手认知")
for r in p2.runs:
    r.text = ""
if p2.runs:
    p2.runs[0].text = TEXT2
else:
    p2.text = TEXT2

# 删除第 3、4 条
body.remove(targets[2]._p)
body.remove(targets[3]._p)

doc.save(str(P))

# 验证
doc2 = Document(str(P))
print()
print("=== 自我评价 ===")
started = False
for p in doc2.paragraphs:
    t = p.text.strip()
    if t == '自我评价':
        started = True
        continue
    if started and t:
        print('  %s' % t[:100])
