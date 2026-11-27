# -*- coding: utf-8 -*-
"""第 3 页填满：加回技能证书章节 + 新增技术决策章节。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from docx.text.paragraph import Paragraph
from pathlib import Path
import copy

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def add_after(anchor_para, text):
    new_p = copy.deepcopy(anchor_para._p)
    anchor_para._p.addnext(new_p)
    para = Paragraph(new_p, anchor_para._parent)
    for r in para.runs:
        r.text = ""
    if para.runs:
        para.runs[0].text = text
    else:
        para.text = text
    return para


def add_desc(anchor_para, text):
    """插入普通说明段（非项目符号）。"""
    return add_after(anchor_para, text)


# 找定位
p_course = None
p_eval_title = None
for p in doc.paragraphs:
    t = p.text.strip()
    if t.startswith('· 主修课程'):
        p_course = p
    elif t == '自我评价':
        p_eval_title = p

if not p_course or not p_eval_title:
    print("❌ 定位失败")
    sys.exit(1)

# ================================================================
# 1. 教育背景后面加回「技能证书」章节
# ================================================================
# 找「教育背景」标题的样式（作为章节标题模板）
p_edu_title = None
for p in doc.paragraphs:
    if p.text.strip() == '教育背景':
        p_edu_title = p
        break

# 直接在当前 word 里插入章节标题（需要 Title 样式）
# 用自我评价标题当模板
import docx.enum.text as _t

# 在「自我评价」标题前插入「技能证书」标题 + 内容
cert_title_p = copy.deepcopy(p_eval_title._p)
p_eval_title._p.addprevious(cert_title_p)
cert_title = Paragraph(cert_title_p, p_eval_title._parent)
for r in cert_title.runs:
    r.text = ""
if cert_title.runs:
    cert_title.runs[0].text = "技能证书"
else:
    cert_title.text = "技能证书"

# 在证书标题后插条目
add_after(cert_title, "· 计算机维修中级工（国家职业资格）")

print("✅ 技能证书章节已加回")

# ================================================================
# 2. 自我评价后面加「技术决策与取舍」
# ================================================================
# 找自评最后一条
p_last_eval = None
started = False
for p in doc.paragraphs:
    t = p.text.strip()
    if t == '自我评价':
        started = True
        continue
    if started and t.startswith('·'):
        p_last_eval = p

if p_last_eval is None:
    print("❌ 找不到自评条目")
    sys.exit(1)

# 插入章节标题
dec_title_p = copy.deepcopy(p_eval_title._p)
p_last_eval._p.addnext(dec_title_p)
dec_title = Paragraph(dec_title_p, p_last_eval._parent)
for r in dec_title.runs:
    r.text = ""
if dec_title.runs:
    dec_title.runs[0].text = "技术决策与取舍"
else:
    dec_title.text = "技术决策与取舍"

DECISIONS = [
    "· 插件化而非写死：最初每接一家模型就改一次业务代码，第二家时改成统一"
    "签名，之后 47 个实现都只是注册文件。代价是抽象本身有成本（每类能力要定义"
    "清楚输入输出），收益是换供应商从 3 天变成 0 行业务改动",

    "· 状态机而非一次性脚本：早期是「从头跑到尾」的脚本，任何一环失败就全废。"
    "改成每阶段完成即原子落盘后，中断可从断点续跑、已完成的自动跳过。"
    "这决定了 40 镜能不能重跑——没有它每次失败都是 ¥168",

    "· 不信任生成结果：模型会返回损坏文件、尺寸错误、内容不合规的产物。"
    "所有产物落盘后都校验可解码性 / 尺寸 / 体积，不合格写进人工待办队列"
    "而不是抛错中断——因为 40 镜里坏 1 个不该让整集停下",

    "· 成本用整数存：最初用浮点存金额，累加 40 次后出现 0.30000000000000004 "
    "这类误差。改成微元整数（1 元 = 1e6 微元）后账目精确，展示时再除。"
    "这个改动只花了半小时，但省掉了以后所有的对账麻烦",

    "· 人工优先级最高：AI 生成再好也有翻车的时候，所以 manual/ 下的文件"
    "优先级永远高于 AI。并且人工图会自动登记为角色定妆照——人工调好的那张"
    "图，本来就该是最标准的参考",

    "· 不用 3D：测试过 Blender 渲染管线（EEVEE 一个简单场景 13 帧 30 秒），"
    "但对水墨风格来说性价比极低——3D 建模一个可用场景要 1-3 天，"
    "而 AI 出图 15 秒一张。最终只在需要精确运镜时考虑，不作为主线",

    "· 单机而非分布式：自用系统不需要高可用，所以没有上 K8s 或消息队列。"
    "但如果要支持多人/多集并发，我会把状态迁到数据库、任务分发做成队列、"
    "API 调用异步化——现在的架构已经留好了这些接口",
]

last = dec_title
for text in DECISIONS:
    last = add_after(last, text)

print("✅ 技术决策与取舍 已加入（%d 条）" % len(DECISIONS))

doc.save(str(P))
print("✅ 已保存")

# 验证
doc2 = Document(str(P))
print()
print("=== 章节结构 ===")
for p in doc2.paragraphs:
    t = p.text.strip()
    if t in ('个人简介', '核心技能', '项目经验', '实习经历',
             '教育背景', '技能证书', '自我评价', '技术决策与取舍'):
        print('  【%s】' % t)
