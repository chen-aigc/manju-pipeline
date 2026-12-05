# -*- coding: utf-8 -*-
"""给 README 加「30 秒版 + 成品展示图 + GIF」。

为什么改：
    2026-12-05 外部评审指出：一个做漫剧的项目，README 全文 0 张图，
    读者（面试官/老板）前 30 秒看不到任何画面，只能靠文字相信它能出片。
    同时 README 有 1,446 行，顶部没有「30 秒能读完」的版本。

改动：
    1. 在标题下插入「30 秒版」：三句话 + 3 个数字
    2. 插入四格成品图（国漫×2 / 写实×2）
    3. 插入 4 秒 GIF（拔剑），证明视频真的会动
    4. 图片放在 docs/images/，用相对路径（GitHub 能直接渲染）

保留：
    · 原有的数字行（文档一致性测试会校验 139 / 46 / 1,974 等）
    · 原有的提交历史说明（保留在 30 秒版之后）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

README = Path(r"D:\deepseek文件区\manju\README.md")

BLOCK = """
## 30 秒版

**做什么**：把「剧本 → 分镜 → 出图 → 出视频 → 配音 → 配乐 → 剪辑 → 素材包」串成一条自动化管线。

**凭什么**：插件层统一 54 个 AI 实现的签名（换供应商只注册一个文件、0 行业务改动）；
每一步原子落盘，中断可续跑；所有产物先校验再采纳；成本记账精确到每笔调用。

**实测到什么程度**：一集 85 秒成片（21 镜全部是 AI 视频）、4 种画风各跑通剧情测试、
40 镜素材包导出 7.6 秒、一集成本 ¥93、617 个测试覆盖 51%。

![四种风格的实测画面](docs/images/showcase.png)

<sub>国漫两镜（同一角色同一场景）+ 写实两镜，均为管线真实产出，未做后期修图</sub>

![拔剑：4 秒动图](docs/images/baijian.gif)

<sub>上图是 21 镜视频里的「拔剑」镜头的 3 秒片段（GitHub 会把 GIF 自动播放）</sub>

| 想先看什么 | 去哪 |
|---|---|
| 完整成片（85 秒，带配音） | [成片交付说明](output/成片交付/说明.md) |
| 效率与成本怎么算的 | [效率与成本一页纸](docs/效率与成本.md) |
| 10 个实测坑（踩过的都写了） | [掘金：我把一集 AI 漫剧跑通之后](https://juejin.cn/post/7710262870713499691) |
| 技术决策为什么这么定 | [架构设计与决策记录](docs/架构设计.md) |
"""


def main():
    t = README.read_text(encoding="utf-8")
    if "## 30 秒版" in t:
        print("  已存在 30 秒版，跳过")
        return 0

    anchor = "> 35,711 行 Python"
    i = t.find(anchor)
    if i < 0:
        print("  ❌ 找不到插入锚点")
        return 1

    # 在数字行「之前」插入 30 秒版；数字行保留在 30 秒版之后
    head = t[:i]
    tail = t[i:]

    # 尝试把数字行放到 30 秒版之后（更合理：先讲故事再给数字）
    block = BLOCK.format()
    new = head.rstrip("\n") + "\n\n---\n" + block + "\n---\n\n" + tail
    README.write_text(new, encoding="utf-8")
    print("  ✅ 已插入 30 秒版 + 成品图 + GIF")
    print("   README 现在 %d 行（原 1,446 行）"
          % len(README.read_text(encoding='utf-8').split('\n')))
    return 0


if __name__ == "__main__":
    sys.exit(main())
