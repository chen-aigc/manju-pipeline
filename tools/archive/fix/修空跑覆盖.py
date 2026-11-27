# -*- coding: utf-8 -*-
"""禁止「空跑测试」写进已有项目 —— 这是刚发生的一次真实数据损坏。

事故：
    用户勾了「空跑测试」，项目名选的是已有的「断剑月白」，点了开始。
    结果：
      · script.json   42046 字节（40 镜真实剧本）→ 61870 字节（假剧本）
      · state.json    9456 字节 → 20745 字节
      · audio/*.mp3   40 镜真实配音 → 全部 -91 dB 静音（mock TTS）

    真实剧本和配音都被覆盖了。剧本从备份恢复，配音还得从成片里提取。

根因：
    空跑用 mock 系插件，产出的是占位图和静音，
    但写文件的位置和真跑完全一样 —— 都写 projects/{项目名}/。
    所以勾了空跑选真实项目，就是拿假数据覆盖真数据。

修法（后端强制，不依赖前端自觉）：
    1. 判定「这是空跑」：providers 里 script=mock 且 image=placeholder
    2. 如果目标项目已经存在（有 chapter 目录），直接 409 拒绝，
       并告诉用户换个项目名
    3. 顺便把通用规则也加上：空跑项目名不允许和已有项目同名
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")
t = P.read_text(encoding="utf-8")

ANCHOR = """    # 防重复提交：同项目 + 集数有交集的任务已经在跑或排队时，直接拒绝。"""

GUARD = """    # 空跑保护：mock 系插件产出的是占位图和静音，写的位置却和真跑一样。
    # 如果目标项目已经存在，空跑会拿假数据覆盖真实剧本/配音/成片。
    # 这个事故真实发生过（断剑月白的 40 镜剧本和配音被一次空跑覆盖）。
    # 所以这里直接拒绝，让用户换个项目名再空跑。
    _is_dry = bool(providers) and (
        providers.get("script") == "mock"
        and providers.get("image") in ("placeholder", "mock"))
    if _is_dry:
        _proj_dir = PROJECTS / str(project)
        if _proj_dir.exists():
            raise HTTPException(409, (
                "「%s」已经有数据了，空跑会用它覆盖真实剧本和配音。"
                "空跑请用一个新项目名（比如 %s_空跑）。"
                % (project, project)))

    # 防重复提交：同项目 + 集数有交集的任务已经在跑或排队时，直接拒绝。"""

if "空跑保护：mock 系插件" in t:
    print("  ⏭ 已存在")
elif ANCHOR in t:
    t = t.replace(ANCHOR, GUARD, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ 已加空跑保护（后端强制）")
else:
    print("  ❌ 没匹配到锚点")

# 确认 Path 已导入
if "from pathlib import Path" in t:
    print("  ✅ Path 已导入")
else:
    print("  ⚠️ 需要确认 Path 导入")
