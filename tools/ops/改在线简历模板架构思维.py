# -*- coding: utf-8 -*-
"""把 05 在线简历模板改成「架构思维领起」+ 修过时数字。

改什么：
    1. 个人优势第一条「多模型集成与抽象」→ 改成「架构思维」（分层与边界）
    2. 第三条「工程可靠性」（78% 并发）→ 改成「成本可控与可观测」（对漫剧公司更值钱）
    3. 修过时数字：9 类 47 个实现 → 10 类 54 个；一集 ¥168 → ¥93（¥168 是历史单价）
    4. 项目经历第一条补「失败设计」

为什么先改个人优势：
    HR 最先看这一段。现在开头是「多模型集成与抽象」——偏实现；
    改成「分层与边界」后，读起来是「这个人会拆系统」，而不是「这个人会接 API」。

⚠️ 这次不在 docx 里重排段落，只做**原位文本替换**。
    昨天重排 01 简历时把 74 条 bullet 全挪了，把三个章节搞乱了一次；
    这次只改文字顺序不动段落顺序，风险最小。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

MAT = Path(r"D:\deepseek文件区\求职材料")
MD = MAT / "05_在线简历填写模板.md"
DOCX = MAT / "05_在线简历填写模板.docx"

# 逐段替换（旧 → 新）。长的放前面，避免短串先被替换掉。
PAIRS = [
    # ---- 1. 个人优势 核心能力一：从「集成与抽象」改成「架构思维」----
    (
        "核心能力一：多模型集成与抽象。设计插件化 Provider 架构，抽象 9 类 AI 能力\n"
        "（剧本/图像/视频/语音/音乐/剪辑/日志/3D场景/电台）共 47 个实现，全部遵循\n"
        "统一输入输出签名。更换 AI 供应商从「改 3 天业务代码」降到「注册 1 个文件、\n"
        "0 行业务改动」。已集成火山方舟 Seedream 5.5、Seedance 2.5、豆包语音 2.0、\n"
        "DeepSeek、ComfyUI、Stable Diffusion 等。",
        "核心能力一：架构思维。把「剧本→分镜→出图→出视频→配音→配乐→剪辑」七阶段\n"
        "异构链拆成插件层 / 核心层 / 服务层：插件层抽象 10 类 AI 能力共 54 个实现\n"
        "（剧本/图像/视频/语音/音乐/剪辑/日志/3D/电台/向量），统一输入输出签名，\n"
        "换供应商从「改 3 天业务代码」降到「注册 1 个文件」；核心层负责编排、状态机、\n"
        "成本与版本；服务层只负责收请求与返回。三层各自可单独替换、单独测试、单独回滚。",
    ),
    # ---- 2. 核心能力二：补一句「把模型不稳定写进架构前提」----
    (
        "核心能力二：AI 生成的可控性。模型输出不稳定是最大的工程挑战，我从五个维度\n"
        "解决：",
        "核心能力二：AI 生成的可控性。模型输出不稳定是最大的工程挑战——我的做法是\n"
        "把它当成**架构前提**而不是异常处理，从五个维度解决：",
    ),
    # ---- 3. 核心能力三：从「并发可靠性」改成「成本可控」----
    (
        "核心能力三：工程可靠性。自测发现 4 进程并发写配置时 78% 的写入会丢失，\n"
        "自研跨进程同步层（文件锁 + mtime 检测 + 原子替换）把丢失率降到 0；为 18 类\n"
        "破坏性操作设计二次确认 + 一次性令牌 + 回收站流程；成本用微元整数记账\n"
        "（1 元 = 1e6 微元）规避浮点误差，精确到分。",
        "核心能力三：成本可控与可观测。三层成本记账（镜头 / 任务 / 日累计），\n"
        "金额用微元整数存储（1 元 = 100 万微元）规避浮点误差；每次 API 调用逐笔落库\n"
        "（token / 图数 / 秒数 / 金额 / 耗时），超预算自动熔断，防止一夜烧穿账户。\n"
        "另自测发现 4 进程并发写配置会丢 78% 写入，自研跨进程同步层把丢失率降到 0。",
    ),
    # ---- 4. 实测数据：更新为当前口径 ----
    (
        "实测数据：出图 ¥0.20/张（15.2 秒）、视频 ¥4.02/4 秒（80.5 秒）、\n"
        "一集 40 镜 API 成本约 ¥168。",
        "实测数据：出图 ¥0.20/张（15.9 秒）、视频 ¥0.26~1.51/秒、一集 40 镜\n"
        "API 成本约 ¥93（按当前单价；早期按涨价前单价算过 ¥168）；角色一致性经自训\n"
        "LoRA 从 0.636 提到 0.747；视频提示词经 A/B 实测运动量提升 2.8 倍。",
    ),
    # ---- 5. 项目经历第一条：架构设计 → 架构分层 + 失败设计 ----
    (
        "1. 架构设计：按插件层/核心层/服务层三层拆分。插件层抽象 9 类 AI 能力共",
        "1. 架构分层：按插件层/核心层/服务层三层拆分。插件层抽象 10 类 AI 能力共",
    ),
    # ---- 6. 其它散落的旧数字 ----
    ("9 类 AI 能力共 47 个实现", "10 类 AI 能力共 54 个实现"),
    ("9 类 AI 能力 47 个", "10 类 AI 能力 54 个"),
    ("47 个实现", "54 个实现"),
]


def fix_text(t):
    n = 0
    for old, new in PAIRS:
        if old and old in t:
            n += t.count(old)
            t = t.replace(old, new)
    return t, n


def main():
    total = 0

    # ---- md ----
    if MD.exists():
        t = MD.read_text(encoding="utf-8")
        t2, n = fix_text(t)
        if n:
            MD.write_bytes(t2.replace(chr(13), "").encode("utf-8"))
        print("  %-30s %2d 处" % (MD.name, n))
        total += n

    # ---- docx（原位替换，不动段落顺序）----
    if DOCX.exists():
        doc = Document(str(DOCX))
        n = 0

        def h(para):
            nonlocal n
            fx, k = fix_text(para.text)
            if k and para.runs:
                para.runs[0].text = fx
                for r in para.runs[1:]:
                    r.text = ""
                n += k

        for para in doc.paragraphs:
            h(para)
        for tb in doc.tables:
            for row in tb.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        h(para)
        if n:
            doc.save(str(DOCX))
        print("  %-30s %2d 处" % (DOCX.name, n))
        total += n

    print("  合计 %d 处" % total)

    # ---- 复查 ----
    print()
    print("  复查（应全部为 ✅）:")
    checks = [
        ("架构思维", "核心能力一已改为架构思维"),
        ("10 类 AI 能力共 54 个", "能力数量已更新"),
        ("¥93", "成本口径已更新"),
        ("架构前提", "失败设计表述已加"),
        ("架构分层", "项目经历已改为架构分层"),
    ]
    text = ""
    if MD.exists():
        text += MD.read_text(encoding="utf-8")
    if DOCX.exists():
        d = Document(str(DOCX))
        text += "\n".join(p.text for p in d.paragraphs)
    for key, label in checks:
        print("    %s %s" % ("✅" if key in text else "❌", label))
    # 旧数字不该再有
    for bad in ("9 类 AI 能力", "47 个实现", "¥168。", "¥168\n"):
        if bad in text:
            print("    ⚠️ 仍存在旧写法: %r" % bad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
