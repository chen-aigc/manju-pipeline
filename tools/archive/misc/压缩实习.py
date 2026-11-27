# -*- coding: utf-8 -*-
"""把实习经历压缩成一行。"""
import sys

from docx import Document
from docx.shared import Pt, Cm
from docx.oxml.ns import qn

sys.stdout.reconfigure(encoding='utf-8')

PATH = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
doc = Document(PATH)

OLD_BULLETS = [
    '· 终端与桌面运维：硬件检测、系统重装、外设（打印机 / 共享）排障，保障办公环境可用性；建立设备台账与故障记录，操作全程留痕。',
    '· 网络与域控支持：协助排查局域网连通性故障，配合完成 AD 域账号分配、共享文件夹权限配置，处理员工日常 IT 报修。',
    '· 环境搭建经验直接反哺个人项目：Linux 服务部署、Nginx 配置、权限与日志排查均为实习期间建立的基础。',
]

NEW_TEXT = ('· 负责终端硬件检测与系统重装、外设排障与局域网连通性排查，'
            '配合完成 AD 域账号与共享权限配置；建立设备台账与故障记录，'
            '操作全程留痕。Linux 部署、Nginx 配置与权限排查的基础即在此期间建立。')

# 找到这 3 条
found = []
for i, p in enumerate(doc.paragraphs):
    if p.text.strip() in OLD_BULLETS:
        found.append(i)

print("找到 %d 条实习 bullet: %s" % (len(found), found))

if len(found) == 3:
    # 第一条改成完整的一行
    first = doc.paragraphs[found[0]]
    for r in list(first.runs):
        r._element.getparent().remove(r._element)
    run = first.add_run(NEW_TEXT)
    run.font.size = Pt(9)
    run.font.name = '微软雅黑'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    # 删掉后两条
    for i in reversed(found[1:]):
        p = doc.paragraphs[i]
        p._element.getparent().remove(p._element)

    print("  ✅ 已压缩为 1 行")
else:
    print("  ❌ 数量不对，未修改")
    for p in doc.paragraphs:
        if '达普特' in p.text or '实习' in p.text:
            print("     ", p.text[:80])

doc.save(PATH)
print()
print("已保存:", PATH)

# 验证
d2 = Document(PATH)
print()
print("=== 实习经历部分 ===")
in_section = False
for p in d2.paragraphs:
    t = p.text.strip()
    if t == '实习经历':
        in_section = True
        print("  [实习经历]")
        continue
    if in_section:
        if t == '教育背景':
            break
        if t:
            print("  ", t[:120])

print()
print("段落数:", len([p for p in d2.paragraphs if p.text.strip()]))
