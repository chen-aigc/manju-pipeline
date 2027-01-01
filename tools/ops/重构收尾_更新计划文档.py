# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""重构收尾：更新 docs/重构计划.md 的「现状」为完成态。

为什么改文档而不是删掉：
    这份文档原本写的是「为什么不拆」。现在拆完了，
    它最有价值的部分变成了「怎么拆的、踩了什么坑」——
    对写代码的人（以及面试官）来说，过程比结论值钱。

改法：
    在文档开头插入「已完成」章节，记录：
        · 拆前/拆后的量化对比
        · 最终目录结构
        · 六个踩过的坑与对应工具
    保留原来的计划部分（作为历史记录）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_refactor")
DOC = R / "docs" / "重构计划.md"
WEB = R / "src" / "manju" / "web"


def main():
    server_lines = len((WEB / "server.py").read_text(encoding="utf-8").split("\n"))
    routers = sorted((WEB / "routers").glob("*.py"))
    rows = []
    total_routes = 0
    for p in routers:
        t = p.read_text(encoding="utf-8")
        n = t.count("@router.")
        total_routes += n
        rows.append("| `routers/%s` | %d | %d |" % (p.name, len(t.split("\n")), n))

    section = """# 重构计划：拆 server.py（已完成）

> **状态：2026-12-05 完成。** 拆前 4,631 行，拆后 %d 行，减 87%%；
> 139 个路由全部迁到 `web/routers/`，路由总数一次没变（121 路径 / 139 操作）。

## 拆完的样子

```
src/manju/web/
├── server.py       %d 行   只剩装配：app 创建 / 三个中间件 / startup 备份 /
│                          include_router / serve()
├── paths.py        路径常量与 safe_rel（动态读 config，测试可 patch）
├── state.py        JobManager 单例 + cancel_all_running
├── deps.py         client_token / current_user
├── helpers.py      read_json / chapter_video / fmt_ts / name_quote /
│                   guess_kind / key_status / build_preview + 三个常量
└── routers/        %d 个模块 / %d 个路由
%s
```

## 怎么保证没拆坏

每一步都跑同一套门禁（`tools/ops/推送前检查.py` 同款）：

```
pytest tests/                     617 个用例
python tools/一键回归.py          18 项
起服务手工打接口                  每个域抽查 3~12 个端点
/openapi.json 对比                路径数与操作数必须和拆前一致
文档一致性测试                    server.py 行数变了要同步文档
```

## 六个坑（都做成了工具）

| # | 坑 | 现象 | 工具 |
|---|---|---|---|
| 1 | 正则切函数不可靠 | `_chapter_dir` 后面是注释+常量，匹配不到 | `重构工具.py`（用 ast.end_lineno） |
| 2 | include_router 懒展开 | 遍历 `app.routes` 数不到拆走的路由，测试假红 | 改读 `app.openapi()["paths"]` |
| 3 | 模块级常量 vs 测试 monkeypatch | `paths.PROJECTS` 固化 → 测试数据写进真实目录 | `projects_dir()` 现读 config |
| 4 | 搬函数漏掉模块级导入 | `time` / `json` / `Path` 没跟过来 → 运行时 500 | `重构检查缺导入.py`（ast 扫未定义名） |
| 5 | 相对导入层级 | `from ..core` 在 routers 里要变成 `from ...core` | `重构第7b步f_修顶层导入.py` |
| 6 | 常量按行区间搬 | 括号配平法把定义漏在 server.py | 按行号整段搬 + 回读校验 |

## 原来写的计划（保留作历史）

下面是拆分之前的判断，可作为「计划 vs 实际」的对照。

""" % (server_lines, server_lines, len(routers), total_routes, "\n".join(rows))

    t = DOC.read_text(encoding="utf-8")
    if "（已完成）" in t:
        print("  文档已更新过，跳过")
        return 0

    # 去掉原来的大标题，换成新章节
    t = t.replace("# 重构计划：拆 server.py 与 orchestrator.py\n", "")
    DOC.write_text(section + t, encoding="utf-8")
    print("  ✅ docs/重构计划.md 已更新（%d 行）"
          % len(DOC.read_text(encoding="utf-8").split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
