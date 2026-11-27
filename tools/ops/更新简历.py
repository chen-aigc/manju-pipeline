# -*- coding: utf-8 -*-
"""用今晚的最新成果更新简历（AI 漫剧管线架构版）。

更新内容：
    1. 个人简介      代码规模、插件数、端点数、测试数
    2. 可追溯与回滚   补数据备份 + 代码快照回滚
    3. 用量审计      补「两套账合并为单一数据源」
    4. 技术栈        端点 128 → 135
    5. 质量保障      重写：456 测试 / 50% 覆盖 / CI
    6. 自我评价      接口数、缺陷数更新

格式处理：
    段落可能由 1~2 个 run 组成，只改 run[0].text 并清空后续 run，
    这样能保留字号/粗体等格式。
"""
import shutil
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区")
DOCX = ROOT / "resume" / "chen-aigc_AI漫剧管线架构_简历.docx"
BAK = ROOT / "resume" / "_备份_改数字前.docx"

# 备份
if not BAK.exists():
    shutil.copy2(DOCX, BAK)
    print("  备份 -> %s" % BAK.name)

doc = Document(str(DOCX))

# ---------- 精确替换（先整段匹配原始文本）----------
REPLACEMENTS = {
    4: (
        "独立设计并实现一套 AI 漫剧自动化生产平台："
        "把「剧本 → 分镜 → 出图 → 出视频 → 配音 → 配乐 → 剪辑」七环节"
        "做成可插拔、可回溯、可审计的生产管线。"
        "规模：28,014 行 Python（97 个文件）、50 个可替换 AI Provider"
        "（10 类能力）、128 个 REST 端点、18 个管理页面、81 个测试脚本。",
        "独立设计并实现一套 AI 漫剧自动化生产平台："
        "把「剧本 → 分镜 → 出图 → 出视频 → 配音 → 配乐 → 剪辑」七环节"
        "做成可插拔、可回溯、可审计的生产管线。"
        "规模：34,185 行 Python（119 个文件）、54 个可替换 AI Provider"
        "（10 类能力）、135 个 REST 端点、18 个管理页面、"
        "456 个 pytest 测试（50% 覆盖率）。",
    ),
    10: (
        "· 可追溯与可回滚：文件级版本快照、镜头变体管理、"
        "回收站式软删除、回滚前置校验（版本存在性/完整性/"
        "内容一致性/任务运行态四重判断）、四种回滚策略"
        "（阻断/等待/取消/强制）",
        "· 可追溯与可回滚：文件级版本快照、镜头变体管理、"
        "回收站式软删除、回滚前置校验（版本存在性/完整性/"
        "内容一致性/任务运行态四重判断）、四种回滚策略"
        "（阻断/等待/取消/强制）；数据自动备份（WAL 模式下用 "
        "SQLite backup API 热备，保留最近 7 份）与代码快照回滚",
    ),
    15: (
        "· 用量审计：SQLite 用量库逐次记录 "
        "token/图数/秒数/字数/金额/耗时，支持按项目·阶段·"
        "服务商·日期聚合；微元整数存储规避浮点误差，"
        "WAL 并发写，记账失败不影响主流程",
        "· 用量审计：SQLite 用量库逐次记录 "
        "token/图数/秒数/字数/金额/耗时，支持按项目·阶段·"
        "服务商·日期聚合；微元整数存储规避浮点误差，"
        "WAL 并发写，记账失败不影响主流程；"
        "发现「汇总账本 vs 明细库」两套账数字对不上"
        "（¥26.85 vs ¥14.12）后合并为单一数据源",
    ),
    21: (
        "· 技术栈：Python（FastAPI 128 端点",
        "· 技术栈：Python（FastAPI 135 端点",
    ),
    27: (
        "· 质量保障：自建 81 个测试/验证脚本覆盖 128 个接口——"
        "全量回归、并发竞争、非法输入、安全测试（路径穿越/越权/"
        "令牌伪造/危险操作绕过/命令注入）。累计定位并修复 14 个缺陷，"
        "其中 3 个严重级：鉴权中间件白名单过宽（任意角色可关闭鉴权 "
        "→ 整个权限体系失效）、改密后旧令牌不失效、"
        "成本追踪因属性名用错而静默失效",
        "· 质量保障：456 个 pytest 测试（26 文件 / 603 断言）"
        "覆盖 50% 代码，核心模块 60–96%（熔断 96% / 金额换算 85% / "
        "权限 78% / 主流程 60%）；CI（GitHub Actions）里 "
        "ruff + pytest 阻塞合并、mypy 报告不阻塞。"
        "覆盖面既有全量回归、并发竞争、非法输入、安全测试"
        "（路径穿越/越权/令牌伪造/危险操作绕过/命令注入），"
        "也补了 API 层冒烟（全部 GET 接口不 5xx）与错误路径"
        "（插件失败降级）。累计定位并修复 42 个缺陷，"
        "其中 5 个严重级：鉴权白名单过宽、改密后旧令牌不失效、"
        "成本追踪属性名用错而静默失效、危险操作身份可从请求体伪造、"
        "新项目点进详情页直接 500",
    ),
    49: (
        "128 个接口、并发、安全边界全部脚本实测，"
        "修复 14 个缺陷（含自己引入的 3 个严重级）",
        "135 个接口、并发、安全边界全部脚本实测，"
        "修复 42 个缺陷（含自己引入的 5 个严重级）",
    ),
}

changed = 0
for idx, (old, new) in REPLACEMENTS.items():
    para = doc.paragraphs[idx]
    full = para.text

    if new in full:
        print("  [%d] 已经是新内容，跳过" % idx)
        continue

    if old not in full:
        print("  [%d] ❌ 找不到原文，跳过" % idx)
        print("       原文: %r" % full[:80])
        continue

    # 替换：改第一个 run，清空其余 run
    replaced = full.replace(old, new)
    if not para.runs:
        print("  [%d] ❌ 没有 run" % idx)
        continue

    para.runs[0].text = replaced
    for r in para.runs[1:]:
        r.text = ""
    changed += 1
    print("  [%d] ✅ 已更新（%d 字 -> %d 字）" % (idx, len(full), len(replaced)))

doc.save(str(DOCX))
print()
print("  共改 %d 段，已保存" % changed)

# 校验：重新打开确认
doc2 = Document(str(DOCX))
print()
print("=== 改后校验 ===")
for idx in (4, 10, 15, 21, 27, 49):
    t = doc2.paragraphs[idx].text
    print("  [%d] %s..." % (idx, t[:70]))
