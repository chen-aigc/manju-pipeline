# -*- coding: utf-8 -*-
"""简历加了两节后变 5 页，把重复且低价值的章节压缩回 4 页。

为什么压这些（不是随便删）：
    · 「可替换的供应商」5 行 —— 核心技能第 1 条「AI 能力集成」已经覆盖，重复
    · 「交付物清单」2 行 —— 面试看素材包实物比看清单强，08 功能清单里也有
    · 「部署与上手」4 行 → 2 行：mock 零成本那条最有价值，其余可合并
    · 「可现场演示」4 行 → 2 行：讲太多演示项没意义，留最硬的
    · 「能力边界」2 行 → 1 行
    · 「成本模型」3 行 → 2 行（保留「视频占 95%」这个关键结论）

不动的：技术决策与取舍（10 条）、实测边界、安全事件处置、企业 IT（新补的）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\01_简历_chen-aigc.docx")

# 目标：把某个小节内的 bullet 数量压缩成若干条（多的删掉，内容合并进保留的）
PLAN = [
    # (小节标题, 要替换成的 bullet 列表)
    ("可替换的供应商", [
        "· 全部遵循统一输入输出签名：换供应商只注册一个文件，业务代码 0 行改动。"
        "已接入剧本 9 家（DeepSeek / 豆包 / 通义 / Kimi / GLM / SiliconFlow / Ollama / OpenAI 兼容 / 人工）、"
        "出图 4 家（豆包 Seedream / 本地 ComfyUI / SDXL / SDWebUI）、视频 5 家（即梦 / 可灵 / 海螺 / Vidu / Blender）、"
        "配音 4 家（火山 Ark / 火山 TTS / Edge TTS / CosyVoice），配乐、剪辑、日志各 4–5 个实现。",
    ]),
    ("交付物清单", [
        "· 分镜图 40 张 / 视频片段 21 段 / 配音 18 句 / SRT 字幕 / 时间轴 CSV / manifest.json / 说明文档；"
        "打包 zip 221 MB、导出耗时 7.6 秒，外部剪辑团队拿到即可开工。",
    ]),
    ("能力边界", [
        "· 输入一段小说（3000–8000 字），输出一集成片（1080p）+ 标准化素材包；"
        "附加能力：3D 场景渲染（Blender）、电台节目（TTS + BGM + 字幕）、AI 多 Agent 狼人杀沙盒（规则引擎纯代码判定）。",
    ]),
    ("部署与上手", [
        "· 一台普通办公电脑就够，不需要显卡：出图 / 视频 / 配音全走云端 API，本地只跑编排与 ffmpeg；"
        "Docker 镜像 633 MB 一条命令启动，.env 填 3 个 key 即可跑真实任务。",
        "· mock 插件零成本走通全链路（约 10 分钟、花 0 元），不填任何 key 也能先看效果；"
        "想省 API 费可切本地 ComfyUI 出图（需 8GB+ 显存），业务代码 0 改动。",
    ]),
    ("可现场演示", [
        "· Web 端 18 个页面（总览 / 任务 / 章节 / 审核 / 成本 / 资源 / 版本 / 快照 / 回收站 / 用户 / 记忆 / 设置…）；"
        "单镜重做可改 seed、换供应商、换提示词，即时出图并保留历史版本。",
        "· 成本账本逐次记账，可按项目 / 阶段 / 服务商 / 日期聚合并导出 Excel；版本任选回滚，误删走回收站。",
    ]),
    ("成本模型", [
        "· 出图 ¥0.20/张 × 40 = ¥8；视频 ¥4.02/4 秒 × 21 段 = ¥84；配音 ¥4.5/万字 ≈ ¥0.45；"
        "一集约 ¥92，40 镜全做动态视频约 ¥168。人工外包参照：4.5 小时 × ¥60 = ¥438。",
        "· 视频占成本 95% —— 所以「不是每镜都做视频」是省钱关键，只给该动的镜做动态。",
    ]),
]


def set_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        para.add_run(text)


def drop(para):
    """删掉整个段落元素（不留空行）。"""
    el = para._p
    el.getparent().remove(el)


def main():
    doc = Document(str(P))
    ps = doc.paragraphs
    titles = [p.text.strip() for p in ps]

    removed = 0
    for sec, new_bullets in PLAN:
        if sec not in titles:
            print("  ⚠️ 找不到小节: %s" % sec)
            continue
        i_sec = titles.index(sec)
        # 收集该小节下的 bullet（到下一个非 bullet 段为止）
        j = i_sec + 1
        bullets = []
        while j < len(ps) and ps[j].text.strip().startswith("·"):
            bullets.append(ps[j])
            j += 1
        if not bullets:
            print("  ⚠️ %s 下没有 bullet" % sec)
            continue

        for k, text in enumerate(new_bullets):
            if k < len(bullets):
                set_text(bullets[k], text)
            else:
                # 不够时把最后一条复制一份
                import copy
                from docx.text.paragraph import Paragraph
                el = copy.deepcopy(bullets[-1]._p)
                bullets[-1]._p.addnext(el)
                set_text(Paragraph(el, bullets[-1]._parent), text)
        # 多余的删掉
        for p in bullets[len(new_bullets):]:
            drop(p)
            removed += 1
        print("  ✅ %-12s %d 条 → %d 条" % (sec, len(bullets), len(new_bullets)))

    doc.save(str(P))
    print("  共删掉 %d 条 bullet" % removed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
