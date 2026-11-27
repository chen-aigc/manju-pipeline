# -*- coding: utf-8 -*-
"""修改简历：扩充 IT 监控系统 + 加病毒事件经历。

直接改现有 docx，保持排版。
"""
import sys

from docx import Document
from docx.shared import Pt, RGBColor
from docx.oxml.ns import qn

sys.stdout.reconfigure(encoding='utf-8')

PATH = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
doc = Document(PATH)

print("修改前段落数:", len(doc.paragraphs))
print()

# ============ 1. 找到 IT 监控系统的 4 条 bullet，替换成更详细的内容 ============
OLD_BULLETS = [
    '· 针对中小微企业网络断线无预警的痛点，独立完成 Web 端与安卓 App 双端的开发、部署与上线，支持实机演示。',
    '· 内网轻量探针定时上报 + 云端巡检双路对比，设备离线 1 分钟内推送钉钉告警。',
    '· 配置 Nginx 反向代理隐藏后端端口，实施 IP 限流与 UA 过滤；后端做防暴力破解（IP 锁定）加固。',
    '· 以自身系统为被测对象完成一轮完整测试：32 条用例、22 条接口自动化脚本，发现并修复越权、CSRF、存储型 XSS 三个安全缺陷。',
]

NEW_LINES = [
    ('· ', '问题与方案：', '中小企业网络断线、设备离线时通常无人知晓，平均滞后数小时才被发现。'
                          '独立开发并上线一套监控系统（Flask + MySQL + Nginx + 阿里云），'
                          '含 Web 端与安卓 App 双端，支持实机演示。'),
    ('· ', '双路探测架构：', '内网轻量探针定时上报 + 云端主动巡检，两路结果交叉比对，'
                           '避免单点失效导致漏报；设备离线 1 分钟内推送钉钉告警，'
                           '故障发现从「等报修」缩短到分钟级。'),
    ('· ', '安全加固：', 'Nginx 反向代理隐藏后端真实端口，配置 IP 限流与 UA 过滤过滤恶意爬虫；'
                       '后端实现登录失败锁定与 CSRF 同源校验；'
                       'SSH 做防爆破配置（禁用密码登录、限制来源 IP）。'),
    ('· ', '以自身系统为被测对象完成一轮完整测试：', '32 条用例覆盖 6 个模块、'
                                                  '22 条 pytest 接口自动化脚本、pytest-html 可视化报告；'
                                                  '通过分析会话机制自行签发 session cookie 绕过登录，'
                                                  '定位并修复越权、CSRF、存储型 XSS 三个安全缺陷，全部回归关闭。'),
    ('· ', '工程化习惯：', '编写一键发布脚本（自动备份 → 健康检查 → 失败回滚），'
                         '库表定时备份与恢复演练；为 AI 日志诊断功能设计数据脱敏校验，'
                         '确认 IP / 库名 / 口令等六类敏感字段在发送前已被替换。'),
]


def make_para(text_segments, size=9.0):
    """创建段落，segments 是 (text, bold) 列表。"""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.left_indent = __import__('docx').shared.Cm(0.4)
    p.paragraph_format.first_line_indent = __import__('docx').shared.Cm(-0.4)
    p.paragraph_format.line_spacing = 1.05
    for text, bold in text_segments:
        r = p.add_run(text)
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.name = '微软雅黑'
        r.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    return p


# 找到 IT 监控系统 4 条 bullet 的位置
target_idx = []
for i, p in enumerate(doc.paragraphs):
    if p.text.strip() in OLD_BULLETS:
        target_idx.append(i)

print("找到旧 bullet 位置:", target_idx)

if len(target_idx) == 4:
    # 从后往前改，避免索引错乱
    # 先把最后 3 条删掉，第一条替换
    for i in reversed(target_idx[1:]):
        p = doc.paragraphs[i]
        p._element.getparent().remove(p._element)
        print("  删除旧 bullet %d" % i)

    # 第一条替换成新的 5 条
    first = doc.paragraphs[target_idx[0]]
    # 在它后面插入新段落
    anchor = first._element

    # 先修改第一条
    for r in list(first.runs):
        r._element.getparent().remove(r._element)
    segs = [('· ', False), (NEW_LINES[0][1], True), (NEW_LINES[0][2], False)]
    for text, bold in segs:
        r = first.add_run(text)
        r.font.size = Pt(9)
        r.font.bold = bold
        r.font.name = '微软雅黑'
        r.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    # 在第一条后面依次插入剩下的 4 条
    for line in NEW_LINES[1:]:
        new_p = make_para([('· ', False), (line[1], True), (line[2], False)])
        anchor.addnext(new_p._element)
        anchor = new_p._element

    print("  ✅ IT 监控系统已扩充为 5 条")
else:
    print("  ❌ 找不到 4 条 bullet，实际找到 %d 条" % len(target_idx))
    for i, p in enumerate(doc.paragraphs):
        if '监控' in p.text or '探针' in p.text or '钉钉' in p.text:
            print("     [%d] %s" % (i, p.text[:80]))

# ============ 2. 自我评价加一条病毒经历 ============
print()
print("查找自我评价的位置...")

# 找最后一条自我评价
last_bullet = None
for p in doc.paragraphs:
    if p.text.startswith('· 对 AI 内容生产的工程化问题'):
        last_bullet = p
        break

if last_bullet is not None:
    print("  找到最后一条自我评价")
    segs = [
        ('· ', False),
        ('安全实战经历：', True),
        ('曾对一起真实木马感染事件做完整处置——证据固定与时间线还原、'
         '样本行为分析、C2 域名封堵（78 个）、整理材料提交杀毒厂商、'
         '并产出完整事件报告。对「系统被攻破之后长什么样」有一手认知，'
         '这直接影响了我把回滚、确认令牌、软删除做进漫剧平台的决策。', False),
    ]
    new_p = make_para(segs)
    last_bullet._element.addnext(new_p._element)
    print("  ✅ 已加病毒经历")
else:
    print("  ❌ 找不到最后一条自我评价")
    for i, p in enumerate(doc.paragraphs[-8:], len(doc.paragraphs) - 8):
        print("     [%d] %s" % (i, p.text[:60]))

doc.save(PATH)
print()
print("已保存:", PATH)

# 验证
d2 = Document(PATH)
print("段落数:", len([p for p in d2.paragraphs if p.text.strip()]))
