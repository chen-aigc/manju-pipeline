# -*- coding: utf-8 -*-
"""简历第二轮：把上一轮新增的内容精简，压回 3 页。

上一轮加了约 286 字，导致从 3 页撑到 4 页（第 4 页只多 6 行）。
这一轮把措辞收紧，净增控制在 100 字以内。
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区")
DOCX = ROOT / "resume" / "chen-aigc_AI漫剧管线架构_简历.docx"

doc = Document(str(DOCX))

REPLACEMENTS = {
    # 4: 数字更新，同时压缩措辞，净增控制在 3 字
    4: (
        "规模：34,185 行 Python（119 个文件）、54 个可替换 AI Provider"
        "（10 类能力）、135 个 REST 端点、18 个管理页面、"
        "456 个 pytest 测试（50% 覆盖率）。",
        "规模：34,185 行 Python（119 个文件）、54 个 AI Provider（10 类）、"
        "135 个 REST 端点、18 个页面、456 个 pytest 测试（50% 覆盖）。",
    ),
    # 10: 备份 + 代码回滚，压缩
    10: (
        "（阻断/等待/取消/强制）；数据自动备份（WAL 模式下用 "
        "SQLite backup API 热备，保留最近 7 份）与代码快照回滚",
        "（阻断/等待/取消/强制）；数据自动备份（SQLite backup API 热备，保留 7 份）"
        "与代码快照回滚",
    ),
    # 15: 账本合并，压缩
    15: (
        "WAL 并发写，记账失败不影响主流程；"
        "发现「汇总账本 vs 明细库」两套账数字对不上"
        "（¥26.85 vs ¥14.12）后合并为单一数据源",
        "WAL 并发写，记账失败不影响主流程；两套账（汇总 vs 明细）"
        "数字对不上（¥26.85 vs ¥14.12）后合并为单一数据源",
    ),
    # 27: 大幅压缩，砍掉重复表述
    27: (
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
        "· 质量保障：456 个 pytest 测试（26 文件 / 603 断言）覆盖 50% 代码，"
        "核心模块 60–96%（熔断 96% / 金额 85% / 权限 78% / 主流程 60%）；"
        "CI 里 ruff + pytest 阻塞合并、mypy 报告不阻塞。覆盖面含全量回归、"
        "并发竞争、非法输入、安全测试（路径穿越/越权/令牌伪造/命令注入）、"
        "API 冒烟（全部 GET 不 5xx）、错误降级。累计修复 42 个缺陷，"
        "5 个严重级：鉴权白名单过宽、改密后旧令牌不失效、成本追踪静默失效、"
        "危险操作身份可从请求体伪造、新项目详情页 500",
    ),
}

changed = 0
for idx, (old, new) in REPLACEMENTS.items():
    para = doc.paragraphs[idx]
    full = para.text
    if new == full:
        print("  [%d] 已是目标内容，跳过" % idx)
        continue
    if old not in full:
        print("  [%d] ❌ 找不到待替换片段" % idx)
        print("       当前: %r" % full[:70])
        continue
    replaced = full.replace(old, new)
    para.runs[0].text = replaced
    for r in para.runs[1:]:
        r.text = ""
    changed += 1
    print("  [%d] ✅ %d 字 -> %d 字" % (idx, len(full), len(replaced)))

doc.save(str(DOCX))
print()
print("  改了 %d 段" % changed)
