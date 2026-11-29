# -*- coding: utf-8 -*-
"""修 05 docx：把「核心能力一/二/三」和「实测数据」四个块整体改写。

为什么上一次没替换成功：
    05 的 md 里这些内容是一个代码块（用 \n 分行的字符串），
    但转成 docx 后**每一行都是一个独立段落**。
    我按 md 的多行字符串去匹配 docx 段落文本，当然匹配不到
    （docx 只提交了 3 处单行替换，跨行的 3 个块全失败）。

这次的做法：
    1. 找到块首段（"核心能力一：…"）
    2. 向后收集连续非空段落，直到遇到空段
    3. 用新内容逐行覆写；行数不一致时：多了就清空末尾、少了就往最后一段追加
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\05_在线简历填写模板.docx")

# 块首关键字 → 新的多行内容
BLOCKS = [
    (
        "核心能力一：",
        [
            "核心能力一：架构思维。把「剧本→分镜→出图→出视频→配音→配乐→剪辑」七阶段",
            "异构链拆成插件层 / 核心层 / 服务层：插件层抽象 10 类 AI 能力共 54 个实现",
            "（剧本/图像/视频/语音/音乐/剪辑/日志/3D/电台/向量），统一输入输出签名，",
            "换供应商从「改 3 天业务代码」降到「注册 1 个文件」；核心层负责编排、状态机、",
            "成本与版本；服务层只负责收请求与返回。三层各自可单独替换、单独测试、单独回滚。",
        ],
    ),
    (
        "核心能力二：",
        [
            "核心能力二：AI 生成的可控性。模型输出不稳定是最大的工程挑战——我的做法是",
            "把它当成架构前提而不是异常处理，从五个维度解决：产物完整性校验（坏图坏视频",
            "进人工待办而不中断流水线）、LLM 输出三级回落解析（JSON 截断自动修复）、",
            "角色定妆照系统（首跑生成并缓存，每镜自动带参考图，解决跨镜换脸换衣）、",
            "场景色调约束（剧本声明色温，消除同场景突变）、视频崩坏检测（抽帧比对相似度）。",
        ],
    ),
    (
        "核心能力三：",
        [
            "核心能力三：成本可控与可观测。三层成本记账（镜头 / 任务 / 日累计），",
            "金额用微元整数存储（1 元 = 100 万微元）规避浮点误差；每次 API 调用逐笔落库",
            "（token / 图数 / 秒数 / 金额 / 耗时），超预算自动熔断，防止一夜烧穿账户。",
            "另自测发现 4 进程并发写配置会丢 78% 写入，自研跨进程同步层把丢失率降到 0。",
        ],
    ),
    (
        "实测数据：",
        [
            "实测数据：出图 ¥0.20/张（15.9 秒）、视频 ¥0.26~1.51/秒、一集 40 镜",
            "API 成本约 ¥93（按当前单价；早期按涨价前单价算过 ¥168）；角色一致性经自训",
            "LoRA 从 0.636 提到 0.747；视频提示词经 A/B 实测运动量提升 2.8 倍。",
        ],
    ),
]

# 单行替换（散落各处）
SINGLE = [
    ("配音 4.5 元/万字符，一集 40 镜成本约 ¥168，误差 <1%。",
     "配音 4.5 元/万字符，一集 40 镜按当前单价约 ¥93（历史口径 ¥168），误差 <1%。"),
    ("- 成本精确到分，一集 ¥168（视频占 95%）",
     "- 成本精确到分，一集约 ¥93（历史口径 ¥168，视频占 95%）"),
    ("1. 架构设计：按插件层/核心层/服务层三层拆分。插件层抽象 9 类 AI 能力共",
     "1. 架构分层：按插件层/核心层/服务层三层拆分。插件层抽象 10 类 AI 能力共"),
]


def set_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        para.add_run(text)


def rewrite_block(paras, start_idx, new_lines):
    """从 start_idx 起连续非空段落 → 用 new_lines 覆写。返回 (改了没, 结束位置)。"""
    end = start_idx
    while end < len(paras) and paras[end].text.strip():
        end += 1
    old_count = end - start_idx
    for i, line in enumerate(new_lines):
        if i < old_count:
            set_text(paras[start_idx + i], line)
        else:
            # 不够就追加到最后一段（同行续写）
            set_text(paras[end - 1],
                     paras[end - 1].text.rstrip() + line)
    # 多了就清空
    for i in range(len(new_lines), old_count):
        set_text(paras[start_idx + i], "")
    return old_count, len(new_lines)


def main():
    doc = Document(str(P))
    paras = doc.paragraphs
    changed = 0

    # 1) 块改写
    for key, lines in BLOCKS:
        idx = next((i for i, p in enumerate(paras)
                    if p.text.strip().startswith(key)), None)
        if idx is None:
            print("  ❌ 找不到块: %s" % key)
            continue
        old_n, new_n = rewrite_block(paras, idx, lines)
        print("  ✅ %-8s %d 行 → %d 行" % (key, old_n, new_n))
        changed += 1

    # 2) 单行替换
    n_single = 0
    for para in paras:
        t = para.text.strip()
        for old, new in SINGLE:
            if t and old in para.text:
                set_text(para, para.text.replace(old, new))
                n_single += 1
                break
    print("  ✅ 单行替换 %d 处" % n_single)

    doc.save(str(P))

    # 3) 复查
    print()
    print("  复查:")
    doc2 = Document(str(P))
    text = "\n".join(p.text for p in doc2.paragraphs)
    for key, label in (
        ("核心能力一：架构思维", "能力一 = 架构思维"),
        ("10 类 AI 能力共 54 个", "能力数量 54"),
        ("架构前提", "失败设计表述"),
        ("核心能力三：成本可控与可观测", "能力三 = 成本可控"),
        ("¥93", "成本口径 ¥93"),
        ("架构分层", "项目经历 = 架构分层"),
    ):
        print("    %s %s" % ("✅" if key in text else "❌", label))
    for bad in ("9 类 AI 能力", "47 个实现", "核心能力三：工程可靠性"):
        if bad in text:
            print("    ⚠️ 仍有旧写法: %s" % bad)
    print()
    print("  段落数: %d" % len(doc2.paragraphs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
