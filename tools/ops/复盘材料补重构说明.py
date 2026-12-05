# -*- coding: utf-8 -*-
"""给求职材料 07_项目复盘 补一段「这件事后来做了」的更新说明。

为什么不是直接改历史数字：
    07 复盘记录的是「当时为什么这么设计」，把 4,624 行改成 590 行会让
    「代价：单文件 4,624 行，改起来要找」这句话失去上下文，
    读者就看不懂「先说代价、后说做了」的对照。
    正确做法是保留原文，紧跟一段「2026-12-05 更新」写清后来拆了。

这也是面试时更好讲的结构：
    当时为什么接受单文件 → 后来为什么改主意 → 改成了什么 → 怎么保证没拆坏
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOC = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.md")

NOTE = """
> **2026-12-05 更新：这个「代价」后来付掉了。**
>
> 服务层已按 URL 前缀拆成 `web/routers/` 12 个模块，
> `server.py` 从 4,631 行降到 590 行（只剩 app 创建、中间件、`include_router` 装配和 `serve()`）。
> 拆分分 9 步提交，每步都跑同一套门禁（629 个用例 + 18 项回归 + openapi 路由数对比），
> **139 个路由一个没丢、一个没多**。
>
> 触发改主意的原因很具体：
> - 每次改一个接口都要在 4,600 行里找位置，改完还要担心碰到隔壁路由
> - 三个人同时改 `server.py` 必冲突（虽然现在是一个人，但这是个定时炸弹）
> - 想写「只测某一块」的测试时，import 整个 server 就得等它加载完
>
> 踩过的坑都留在 `docs/重构计划.md` 里（比如新版 FastAPI 的 `include_router` 是懒展开的，
> 遍历 `app.routes` 数不到拆走的路由，会导致测试假绿）。
"""


def main():
    t = DOC.read_text(encoding="utf-8")
    if "这个「代价」后来付掉了" in t:
        print("  已加过更新说明，跳过")
        return 0

    anchor = "**这是自用系统和生产系统的区别。** 生产系统需要模块化、需要热更新、需要多人协作。自用系统要的是「一个人能维护」。"
    if anchor not in t:
        raise SystemExit("找不到锚点段落")

    t = t.replace(anchor, anchor + "\n" + NOTE, 1)
    DOC.write_text(t, encoding="utf-8")
    print("  ✅ 07_项目复盘 已补更新说明（+%d 行）" % NOTE.count("\n"))

    # 回读确认
    h = DOC.read_text(encoding="utf-8")
    for k in ["590 行", "12 个模块", "139 个路由"]:
        print("    %s 含「%s」" % ("✅" if k in h else "❌", k))
    return 0


if __name__ == "__main__":
    sys.exit(main())
