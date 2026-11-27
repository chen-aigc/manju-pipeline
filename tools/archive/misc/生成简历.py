# -*- coding: utf-8 -*-
"""生成漫剧管线架构方向的简历。"""
import sys
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx'

doc = Document()

# ---------- 页面设置 ----------
sec = doc.sections[0]
sec.top_margin = Cm(1.5)
sec.bottom_margin = Cm(1.5)
sec.left_margin = Cm(1.8)
sec.right_margin = Cm(1.8)

# ---------- 默认字体 ----------
style = doc.styles['Normal']
style.font.name = '微软雅黑'
style.font.size = Pt(9.5)
style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
style.paragraph_format.space_after = Pt(2)
style.paragraph_format.line_spacing = 1.15


def add_para(text, size=9.5, bold=False, color=None, space_before=0,
             space_after=2, indent=None, align=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    if indent is not None:
        p.paragraph_format.left_indent = Cm(indent)
    if align is not None:
        p.alignment = align
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = '微软雅黑'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    if color:
        run.font.color.rgb = RGBColor(*color)
    return p


def add_section(title):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(title)
    run.font.size = Pt(11)
    run.font.bold = True
    run.font.name = '微软雅黑'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
    # 下划线边框
    pPr = p._p.get_or_add_pPr()
    from docx.oxml import OxmlElement
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:space'), '1')
    bottom.set(qn('w:color'), '999999')
    pBdr.append(bottom)
    pPr.append(pBdr)
    return p


def add_bullet(text, indent=0.4):
    """用 · 做项目符号，避免依赖样式。"""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(1.5)
    p.paragraph_format.left_indent = Cm(indent)
    p.paragraph_format.first_line_indent = Cm(-0.4)
    run = p.add_run('· ' + text)
    run.font.size = Pt(9.5)
    run.font.name = '微软雅黑'
    run.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    return p


def add_kv(label, text, indent=0.4):
    """标签 + 内容（标签加粗）。"""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(1.5)
    p.paragraph_format.left_indent = Cm(indent)
    p.paragraph_format.first_line_indent = Cm(-0.4)

    r1 = p.add_run('· ' + label + '：')
    r1.font.size = Pt(9.5)
    r1.font.bold = True
    r1.font.name = '微软雅黑'
    r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    r2 = p.add_run(text)
    r2.font.size = Pt(9.5)
    r2.font.name = '微软雅黑'
    r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    return p


# ================================================================
# 头部
# ================================================================
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(2)
run = p.add_run('chen-aigc')
run.font.size = Pt(20)
run.font.bold = True
run.font.name = '微软雅黑'
run.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(1)
run = p.add_run('求职意向：AI 应用开发 / 漫剧管线架构 / 多模态内容生成工程')
run.font.size = Pt(10.5)
run.font.bold = True
run.font.name = '微软雅黑'
run.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(6)
run = p.add_run('【已移除】   |   【已移除】   |   重庆市永川区   |   '
                '2026 届大专   |   可即时到岗')
run.font.size = Pt(9)
run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
run.font.name = '微软雅黑'
run.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

# ================================================================
# 个人简介
# ================================================================
add_section('个人简介')
add_para(
    '独立设计并实现一套 AI 漫剧自动化生产平台：把「剧本 → 分镜 → 出图 → 出视频 → '
    '配音 → 配乐 → 剪辑」七环节做成可插拔、可回溯、可审计的生产管线。'
    '系统含 22 个可替换的 AI Provider（7 类能力）、110 个 API 端点、15 个管理页面，'
    '代码约 2.4 万行。核心关注点是管线架构本身——'
    '如何在模型能力不稳定、结果不可复现的前提下，保证生产可重入、成本可核算、'
    '误操作可回滚。',
    size=9.5, indent=0.3,
)

# ================================================================
# 核心技能
# ================================================================
add_section('核心技能')

add_kv('管线架构',
       '多阶段流水线编排（阶段/项目/任务三层进度模型）、插件化 Provider 抽象'
       '（7 类能力统一签名）、断点续跑与幂等重入、失败降级与人工兜底队列')
add_kv('可追溯与可回滚',
       '文件级版本快照、镜头变体管理、回收站式软删除、'
       '回滚前置校验（版本存在性/完整性/内容一致性/任务运行态四重判断）、'
       '四种回滚策略（阻断/等待/取消/强制）')
add_kv('并发与调度',
       '优先级队列（含防饿死的时间衰减）、动态并发热调整、'
       '滑动窗口 QPS 限流 + 并发上限 + 日配额三层限流')
add_kv('多进程一致性',
       '自研跨进程状态同步层：文件锁（msvcrt/fcntl 双实现）+ mtime 变更检测 + '
       '原子读改写 + 损坏自愈；解决 CLI 与 Web 服务双进程同时操作的状态错乱')
add_kv('安全工程',
       'PBKDF2-SHA256 密码存储、HMAC 会话签名与吊销机制、'
       'RBAC（4 角色 / 27 权限点）、危险操作二次确认（参数哈希防篡改、'
       '一次性令牌）、统一输入校验（白名单 / 长度 / 保留名）、HTTP 层限流')
add_kv('成本与资源',
       '三层成本记账（镜头 / 任务 / 日累计）+ 预算阈值告警、'
       'GPU 显存与利用率采样、资源扫描与 LRU 淘汰、配额守护')
add_kv('AI 能力集成',
       '本地推理（ComfyUI + Stable Diffusion 1.5 + ControlNet + IP-Adapter + LoRA）；'
       '云端 API（火山方舟 Seedream / Seedance、可灵、通义万相）；'
       '大模型结构化输出（JSON Schema 约束 + 截断自动修复）')
add_kv('技术栈',
       'Python（FastAPI / 多线程 / 文件锁）、原生 JS 单页应用、'
       'SQLite/JSON 持久化、ffmpeg、PyTorch 生态、Linux / Windows 双平台')

# ================================================================
# 项目经验
# ================================================================
add_section('项目经验')

# ---- 项目一 ----
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(4)
p.paragraph_format.space_after = Pt(2)
r1 = p.add_run('AI 漫剧自动化生产平台')
r1.font.size = Pt(10.5)
r1.font.bold = True
r1.font.name = '微软雅黑'
r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

r2 = p.add_run('　　独立设计与开发　|　Python · FastAPI · ComfyUI · 多模态 API')
r2.font.size = Pt(9)
r2.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
r2.font.name = '微软雅黑'
r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

add_kv('项目背景',
       'AI 短剧/漫剧的生产链路涉及大模型写稿、文生图、图生视频、TTS、BGM、'
       '视频合成等多个异构环节，任意一环换供应商都要改代码；'
       '而且生成结果不可复现、成本波动大、误操作后难以恢复。'
       '目标是做一个"换模型不改管线、每一步都可回溯、每一分钱都可核算"的生产底座。')

add_kv('架构设计',
       '按「插件层 / 核心层 / 服务层」三层拆分：插件层抽象 7 类能力（剧本/图像/视频/'
       '语音/音乐/剪辑/日志）共 22 个实现，全部遵循统一输入输出签名，'
       '更换供应商只需注册新插件；核心层负责任务编排、状态机、成本记账、'
       '版本管理与一致性校验；服务层提供 110 个 REST 端点和 15 个管理页面。')

add_kv('关键设计决策',
       '① 状态机而非一次性脚本——每阶段完成后原子落盘状态，'
       '中断后可从断点续跑，已完成项自动跳过；'
       '② 一律不信任生成结果——每个产物落盘后做完整性校验（可解码性 / 尺寸 / 体积），'
       '校验失败写入人工待办队列而不是直接抛错中断整条流水线；'
       '③ 删除一律先进回收站——所有破坏性操作（批量删除 / 资源清理 / 版本淘汰）'
       '统一走软删除，保留期可配，支持按条目还原；'
       '④ 危险操作两段式确认——先申请令牌（含影响预览与参数哈希），'
       '再凭令牌执行，令牌一次性且 5 分钟过期，参数被篡改立即拒绝。')

add_kv('技术亮点',
       '设计并实现跨进程状态同步层：以「文件锁 + mtime 变更检测 + 原子替换」解决'
       'CLI 与 Web 服务双进程同时读写同一份状态文件时的丢失更新问题，'
       '经 4 进程并发各写 25 次的压力验证，计数无丢失（此前同场景丢失率 78%）；'
       '实现大模型 JSON 输出的容错解析：针对输出被截断的场景，'
       '通过括号栈回溯 + 安全截断点修复，将「模型输出不完整即整条流水线失败」'
       '转为「可用部分继续、并向用户明示丢弃范围」。')

add_kv('质量保障',
       '自建测试体系覆盖 110 个接口：GET/POST 全量回归、'
       '并发竞争验证、非法输入验证、安全测试（路径穿越 / 越权 / '
       '令牌伪造 / 危险操作绕过 / 命令注入 / 信息泄露 / 资源耗尽）；'
       '测试驱动下累计定位并修复 14 个缺陷，其中 3 个为严重级——'
       '包括一处鉴权中间件白名单过宽导致任意角色可关闭鉴权、'
       '进而使全部权限体系失效的问题。')

add_kv('项目状态',
       '管线全链路已完成端到端验证（七阶段全部跑通、产物完整、状态与成本记录一致）。'
       '为控制成本，图像环节当前使用占位实现验证管线正确性；'
       '真实云端图像模型已完成插件开发与接口验证，尚未开通服务配额。')

# ---- 项目二 ----
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(6)
p.paragraph_format.space_after = Pt(2)
r1 = p.add_run('企业 IT 资产自动化监控系统')
r1.font.size = Pt(10.5)
r1.font.bold = True
r1.font.name = '微软雅黑'
r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

r2 = p.add_run('　　独立开发与云端部署　|　Flask · MySQL · Nginx · 阿里云')
r2.font.size = Pt(9)
r2.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
r2.font.name = '微软雅黑'
r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

add_bullet('针对中小微企业网络断线无预警的痛点，独立完成 Web 端与安卓 App 双端的'
           '开发、部署与上线，支持实机演示。')
add_bullet('内网轻量探针定时上报 + 云端巡检双路对比，设备离线 1 分钟内推送钉钉告警。')
add_bullet('配置 Nginx 反向代理隐藏后端端口，实施 IP 限流与 UA 过滤；'
           '后端做防暴力破解（IP 锁定）加固。')
add_bullet('以自身系统为被测对象完成一轮完整测试：32 条用例、22 条接口自动化脚本，'
           '发现并修复越权、CSRF、存储型 XSS 三个安全缺陷。')

# ================================================================
# 实习经历
# ================================================================
add_section('实习经历')

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(2)
p.paragraph_format.space_after = Pt(2)
r1 = p.add_run('重庆达普特科技有限公司　|　运维实习生')
r1.font.size = Pt(9.5)
r1.font.bold = True
r1.font.name = '微软雅黑'
r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
r2 = p.add_run('\t2026.04 – 2026.06')
r2.font.size = Pt(9)
r2.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
r2.font.name = '微软雅黑'
r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

add_bullet('终端与桌面运维：硬件检测、系统重装、外设（打印机 / 共享）排障，'
           '保障办公环境可用性；建立设备台账与故障记录，操作全程留痕。')
add_bullet('网络与域控支持：协助排查局域网连通性故障，配合完成 AD 域账号分配、'
           '共享文件夹权限配置，处理员工日常 IT 报修。')
add_bullet('环境搭建经验直接反哺个人项目：Linux 服务部署、Nginx 配置、'
           '权限与日志排查均为实习期间建立的基础。')

# ================================================================
# 教育背景
# ================================================================
add_section('教育背景')

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(2)
p.paragraph_format.space_after = Pt(2)
r1 = p.add_run('重庆城市职业学院　|　计算机应用技术　|　大专')
r1.font.size = Pt(9.5)
r1.font.bold = True
r1.font.name = '微软雅黑'
r1.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
r2 = p.add_run('\t2023.09 – 2026.06')
r2.font.size = Pt(9)
r2.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
r2.font.name = '微软雅黑'
r2.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

add_bullet('主修课程：PHP 基础开发、前端 JS 设计、响应式开发技术、数据库。')

# ================================================================
# 证书
# ================================================================
add_section('技能证书')
add_bullet('计算机维修中级工（国家职业资格）')

# ================================================================
# 自我评价
# ================================================================
add_section('自我评价')

add_bullet('偏架构而非功能：面对一个需求，习惯先问"这一步失败了会怎样、'
           '能不能回退、怎么知道钱花在哪"，再动手写功能。'
           '漫剧系统的回收站、回滚校验、成本记账都不是需求方要求的，'
           '是自己在开发过程中撞到问题后补上的。')
add_bullet('有验证习惯：不轻信"看起来能跑"。'
           '项目的 110 个接口、并发场景、安全边界都写了脚本实测，'
           '并因此发现并修复了 14 个缺陷——包括自己引入的。')
add_bullet('能诚实评估边界：清楚项目当前验证到什么程度、'
           '哪些部分只有架构没有真实数据支撑，不做超出实际的表述。')
add_bullet('对 AI 内容生产的工程化问题有持续兴趣：'
           '模型能力会变，但"异构能力的编排、结果的可控与可追溯"是长期问题。')

doc.save(OUT)
print("已生成:", OUT)
print()

# 验证
d2 = Document(OUT)
print("段落数:", len(d2.paragraphs))
print("非空段落:", len([p for p in d2.paragraphs if p.text.strip()]))
print()
print("=== 内容预览 ===")
for p in d2.paragraphs:
    if p.text.strip():
        print("  ", p.text[:100])
