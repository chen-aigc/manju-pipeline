# -*- coding: utf-8 -*-
"""给漫剧项目加 3 个具体场景，插在「项目状态」之前。"""
import sys

from docx import Document
from docx.shared import Pt, Cm
from docx.oxml.ns import qn

sys.stdout.reconfigure(encoding='utf-8')

PATH = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'
doc = Document(PATH)

# 3 个场景（每条一段，带加粗小标题）
SCENARIOS = [
    ('场景一 · 双进程状态打架',
     '开发期用 CLI 调参数、用 Web 看效果，两边同时改配置时后写的会静默覆盖先写的。'
     '自测一次，4 个进程各写 25 次计数，最终只留下 22 —— 78% 的写入丢失。'
     '根因是两边各自持内存副本，写回时整体覆盖。'
     '解法是自己写一层状态存储：文件锁（Windows msvcrt / Linux fcntl 双实现）'
     '包住整个「读-改-写」，加 mtime 变更检测避免用旧缓存，'
     '加临时文件+原子替换避免读到半截文件。改完同样的测试 100/100。'),
    ('场景二 · 大模型输出说到一半断了',
     '剧本阶段的 JSON 输出偶尔会被截断，整条流水线直接失败，40 镜白跑。'
     '问题在于之前的解析器只会「解析成功或抛异常」两种结局。'
     '改成三级回落：直接解析 → 截取花括号区间 → 括号栈回溯修复。'
     '第三级会扫描未闭合的 { [ 和字符串状态，回退到最近的安全截断点再补齐括号。'
     '关键是修复后必须显式告警「丢弃了多少内容、还剩几个镜头」，'
     '绝不能悄悄返回一份残缺脚本让后面的环节继续跑。'),
    ('场景三 · 危险操作必须能撤回',
     '自己用批量删除清理测试数据时误删了一整集产出，当时没有任何恢复手段。'
     '之后把 18 类破坏性操作全部改走同一条流程：前端二次确认（显示影响预览）'
     '→ 申请一次性令牌（参数哈希绑定，篡改即拒绝）→ 移入回收站（保留 7 天）'
     '→ 飞书通知。回滚也不是直接覆盖，先做六重校验：版本存在性、文件完整性、'
     '任务运行态、内容一致性、差异统计、磁盘空间；'
     '有任务在跑时按四种策略处理（阻断/等待/取消/强制）。'),
]


def make_para(label, text, size=9.0):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.first_line_indent = Cm(-0.4)
    p.paragraph_format.line_spacing = 1.05

    r0 = p.add_run('· ')
    r0.font.size = Pt(size)
    r0.font.name = '微软雅黑'
    r0.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    r1 = p.add_run(label + '：')
    r1.font.size = Pt(size)
    r1.font.bold = True
    r1.font.name = '微软雅黑'
    r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    r2 = p.add_run(text)
    r2.font.size = Pt(size)
    r2.font.name = '微软雅黑'
    r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    return p


# 找到「项目状态」段，插在它前面
target = None
for p in doc.paragraphs:
    if p.text.startswith('· 项目状态：'):
        target = p
        break

if target is None:
    print("❌ 找不到「项目状态」段")
    sys.exit(1)

print("找到「项目状态」段，在它前面插入 3 个场景")

anchor = target._element
for label, text in SCENARIOS:
    new_p = make_para(label, text)
    anchor.addprevious(new_p._element)
    print("  ✅ 插入:", label)

doc.save(PATH)
print()
print("已保存:", PATH)

# 验证
d2 = Document(PATH)
print()
print("=== 项目经验部分 ===")
in_proj = False
for p in d2.paragraphs:
    t = p.text.strip()
    if t.startswith('项目经验'):
        in_proj = True
        continue
    if in_proj and t.startswith('企业 IT'):
        break
    if in_proj and t:
        print("  ", t[:100])

print()
print("总段落:", len([p for p in d2.paragraphs if p.text.strip()]))
