# -*- coding: utf-8 -*-
"""简历第三轮：压回 3 页。

现状：6422 字 / 4 页（第 4 页溢出 6 行）。原来的 3 页约 6216 字。
目标：省约 200 字，把总字数压回 6216 左右。

省法：
    · 段 27 质量保障：收紧措辞（保留 456 测试 / 50% / CI 这些新卖点）
    · 段 10 可回滚：收紧（保留备份 + 代码回滚）
    · 段 15 审计：收紧（保留账本合并）
    · 段 4  简介：数字表述更紧凑
    · 段 8  容器化：砍掉「本地被顺带装上」这类过程细节
    · 段 38 企业系统测试：砍掉与段 27 重复的测试细节
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

DOCX = Path(r"D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx")
doc = Document(str(DOCX))


def replace_in(para, old, new):
    """在段落里替换字符串，保留第一个 run 的格式。"""
    full = para.text
    if new == full:
        return "skip"
    if old not in full:
        return "miss"
    replaced = full.replace(old, new)
    para.runs[0].text = replaced
    for r in para.runs[1:]:
        r.text = ""
    return (len(full), len(replaced))


JOBS = [
    # [4] 简介：数字紧凑
    (4,
     "规模：34,185 行 Python（119 个文件）、54 个 AI Provider（10 类）、"
     "135 个 REST 端点、18 个页面、456 个 pytest 测试（50% 覆盖）。",
     "规模：34,185 行 Python（119 个文件）、54 个 AI Provider（10 类）、"
     "135 个 REST 端点、18 个页面、456 个测试（50% 覆盖）。"),

    # [8] 容器化：砍过程细节
    (8,
     "；暴露 requirements.txt 缺 python-multipart（本地被顺带装上，"
     "只有干净镜像能发现）；改用 imageio-ffmpeg 自带二进制替代 apt 装 ffmpeg，"
     "镜像 1.02 GB → 633 MB、构建从卡死变 60 秒",
     "；干净镜像暴露 requirements.txt 缺 python-multipart；"
     "用 imageio-ffmpeg 自带二进制替代 apt 装 ffmpeg，"
     "镜像 1.02 GB → 633 MB、构建从卡死变 60 秒"),

    # [10] 可回滚：收紧
    (10,
     "· 可追溯与可回滚：文件级版本快照、镜头变体管理、回收站式软删除、"
     "回滚前置校验（版本存在性/完整性/内容一致性/任务运行态四重判断）、"
     "四种回滚策略（阻断/等待/取消/强制）；数据自动备份（SQLite backup API 热备，保留 7 份）"
     "与代码快照回滚",
     "· 可追溯与可回滚：文件级版本快照、镜头变体管理、回收站式软删除、"
     "回滚前置校验（版本/完整性/内容/运行态四重判断）、四种回滚策略"
     "（阻断/等待/取消/强制）；数据自动备份（SQLite backup API 热备）"
     "+ 代码快照回滚"),

    # [15] 审计：收紧
    (15,
     "· 用量审计：SQLite 用量库逐次记录 token/图数/秒数/字数/金额/耗时，"
     "支持按项目·阶段·服务商·日期聚合；微元整数存储规避浮点误差，"
     "WAL 并发写，记账失败不影响主流程；两套账（汇总 vs 明细）"
     "数字对不上（¥26.85 vs ¥14.12）后合并为单一数据源",
     "· 用量审计：SQLite 用量库逐次记录 token/图数/秒数/字数/金额/耗时，"
     "支持按项目·阶段·服务商·日期聚合；微元整数规避浮点误差，WAL 并发写，"
     "记账失败不影响主流程；两套账对不上（¥26.85 vs ¥14.12）后合并为单一数据源"),

    # [27] 质量保障：收紧，保留核心卖点
    (27,
     "· 质量保障：456 个 pytest 测试（26 文件 / 603 断言）覆盖 50% 代码，"
     "核心模块 60–96%（熔断 96% / 金额 85% / 权限 78% / 主流程 60%）；"
     "CI 里 ruff + pytest 阻塞合并、mypy 报告不阻塞。覆盖面含全量回归、"
     "并发竞争、非法输入、安全测试（路径穿越/越权/令牌伪造/命令注入）、"
     "API 冒烟（全部 GET 不 5xx）、错误降级。累计修复 42 个缺陷，"
     "5 个严重级：鉴权白名单过宽、改密后旧令牌不失效、成本追踪静默失效、"
     "危险操作身份可从请求体伪造、新项目详情页 500",
     "· 质量保障：456 个 pytest 测试（26 文件 / 603 断言）覆盖 50% 代码，"
     "核心模块 60–96%（熔断 96% / 金额 85% / 权限 78% / 主流程 60%），"
     "CI 里 ruff + pytest 阻塞合并；覆盖并发竞争、非法输入、"
     "安全测试（路径穿越/越权/令牌伪造/命令注入）与错误降级。"
     "累计修复 42 个缺陷，5 个严重级：鉴权白名单过宽、改密后旧令牌不失效、"
     "成本追踪静默失效、危险操作身份可伪造、新项目详情页 500"),

    # [38] 企业系统测试：砍重复细节
    (38,
     "· 以自身系统为被测对象完成一轮完整测试：32 条用例覆盖 6 个模块、"
     "22 条 pytest 接口自动化脚本、pytest-html 可视化报告；"
     "通过分析会话机制自行签发 session cookie 绕过登录，"
     "定位并修复越权、CSRF、存储型 XSS 三个安全缺陷，全部回归关闭。",
     "· 以自身系统为被测对象完成一轮完整测试：32 条用例覆盖 6 个模块、"
     "22 条 pytest 接口自动化、pytest-html 报告；通过分析会话机制"
     "自行签发 cookie 绕过登录，定位修复越权、CSRF、存储型 XSS 三个缺陷，"
     "全部回归关闭。"),
]

before_total = sum(len(p.text) for p in doc.paragraphs)
changed = 0
for idx, old, new in JOBS:
    r = replace_in(doc.paragraphs[idx], old, new)
    if isinstance(r, tuple):
        changed += 1
        print("  [%2d] ✅ %d -> %d 字（省 %d）" % (idx, r[0], r[1], r[0] - r[1]))
    elif r == "skip":
        print("  [%2d] 已是目标内容" % idx)
    else:
        print("  [%2d] ❌ 找不到片段" % idx)
        print("       当前: %r" % doc.paragraphs[idx].text[:60])

doc.save(str(DOCX))
after_total = sum(len(p.text) for p in doc.paragraphs)
print()
print("  总字数: %d -> %d（省 %d）" % (before_total, after_total,
                                     before_total - after_total))
print("  改了 %d 段" % changed)
