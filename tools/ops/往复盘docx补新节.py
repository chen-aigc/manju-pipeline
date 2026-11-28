# -*- coding: utf-8 -*-
"""把今天新增的两段内容插进 07_项目复盘_完整版.docx（保留原排版）。

为什么用「插入」而不是「从 md 重新生成」：
    07 这个 docx 是几十页的正式材料，重新生成的排版风格和原来不一致，
    风险大。这里只在章节末尾插几段，字体按原文档（微软雅黑 10.5 / 标题 15）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

P = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.docx")


def insert_plain(anchor, text, size=10.5, bold=False):
    new = anchor.insert_paragraph_before()
    run = new.add_run(text)
    run.font.name = "微软雅黑"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    run.font.size = Pt(size)
    run.font.bold = bold
    return new


def insert_heading(anchor, text, size=15.0):
    return insert_plain(anchor, text, size=size, bold=True)


def main():
    doc = Document(str(P))

    a8 = None
    a93 = None
    for para in doc.paragraphs:
        t = para.text.strip()
        if t.startswith("八、如果重来会怎么改"):
            a8 = para
        if t.startswith("9.3 认知收获"):
            a93 = para

    if a8 is None or a93 is None:
        print("  ❌ 找不到锚点：八=%s 9.3=%s" % (a8 is not None, a93 is not None))
        return 1

    # 已经插过就别重复插
    joined = "\n".join(p.text for p in doc.paragraphs)
    if "7.7 视频提示词" in joined:
        print("  已经插过了，跳过")
        return 0

    # ---- 七、7.7 ----
    insert_heading(a8, "7.7 视频提示词「拼了但没接上」")
    insert_plain(a8, "分镜数据里 17 个字段是齐的，图片阶段拼得很足，"
                     "视频阶段却只读了一个静态描述。")
    insert_plain(a8, "结果是成片「静帧 + 轻微晃动」，没有动作设计 —— "
                     "我一度以为是对手模型更强，逐帧比对别人的片子才发现："
                     "差的是我们自己的提示词拼装，不是模型能力。")
    insert_plain(a8, "同时引擎的时长上限被管线写死了 5 秒，want 参数还被配置吞掉 —— "
                     "引擎支持 15/30 秒，实际永远出 4 秒。")
    insert_plain(a8, "")

    # ---- 9.2 第 4 条 ----
    insert_heading(a93, "4. 「测试污染生产数据」是最容易漏的一类坑", size=10.5)
    insert_plain(a93, "跑测试时数据写进了真实目录，肉眼看不出来 —— "
                     "直到在网页上看到 __api_test__、__detail_test__、"
                     "【测试】这是一条测试告警 这些鬼东西。")
    insert_plain(a93, "排查下来是四处「模块级捕获」在作怪："
                     "JobManager 在 __init__ 里存了目录（patch server.PROJECTS 拦不住）；"
                     "alerting 的单例在 import 时求值；"
                     "queue_tasks 在线程里才解析路径、晚于测试结束；"
                     "安全测试打真实服务，取消任务后服务线程还会回写一次 state.json。")
    insert_plain(a93, "教训：模块级常量 + 后台线程 + 后置 patch，这三样凑一起就是必然漏。"
                     "修法是 conftest 里 autouse fixture 把数据/告警/任务队列/"
                     "JobManager 四处一起指到 tmp，再在回归收尾加一道清扫。")
    insert_plain(a93, "")

    doc.save(str(P))
    print("  ✅ 已插入 7.7 与 9.2 第 4 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
