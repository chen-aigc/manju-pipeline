# -*- coding: utf-8 -*-
"""更新监控项目的文档：补上「31 条单元测试 + CI」带来的变化。

同时修 缺陷清单 里 D9 的状态（依赖已锁版本）。
注意：**不要用 PowerShell here-string 跑含反引号的 Python 代码** ——
      @"..."@ 会把反引号当转义符，上次就把字符串吃坏了。写成文件最稳。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def update_defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D9 · requirements.txt 没锁版本",
                  "### D9 · requirements.txt 没锁版本 ✅ 已修（2026-12-06）")
    t = t.replace("工时：30 分钟\n",
                  "工时：30 分钟 → **已修**：按线上实测版本锁了 7 个直接依赖\n", 1)
    t = t.replace("| D16 | 8 条路由没测试覆盖",
                  "| D16 | 8 条路由没测试覆盖（核心逻辑已补 31 条单测，路由级仍缺）")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D9 标记已修、D16 说明进展")


def update_eval():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    if "31 条单元测试" in t:
        print("  - 水平评估已更新过")
        return
    t = t.replace(
        "| 测试 | **4 / 10** | 22 条用例只覆盖 8/16 路由；全部是打真实服务的集成测试，无单元测试 |",
        "| 测试 | **5.5 / 10** | 22 条集成测试 + **31 条单元测试**（2026-12-06 补）；核心逻辑已覆盖，8/16 路由仍无接口测试 |")
    t = t.replace(
        "| 工程化 | **5 / 10** | 今天才建 git；无 CI、无依赖锁定、无代码规范检查 |",
        "| 工程化 | **6.5 / 10** | 已建 git + **GitHub Actions CI** + 依赖锁版本（2026-12-06）；仍无 lint 门禁 |")
    t = t.replace("**综合：6.0 / 10**", "**综合：6.4 / 10**（2026-12-06 补单测与 CI 后）")
    t = t.replace("### 2.3 测试（4/10，最弱项之一）",
                  "### 2.3 测试（5.5/10，2026-12-06 已补单元测试）")
    t = t.replace(
        "**为什么这是硬伤**：改 `run_ping_scan`、`build_daily_digest`、`sanitize` 这些\n"
        "**核心逻辑**，一条测试都不会红。而它们恰恰是最容易改错的地方。",
        "**2026-12-06 已补 `tests/test_units.py`（31 条）**，覆盖：\n\n"
        "```\n"
        "脱敏六类（私网/公网 IP、邮箱、口令、连接串、额外词）+ 截断提示\n"
        "消息结构（system/user、摘要与设备信息注入）\n"
        "CSRF 同源判定（跨站 403、无 Origin 放行、GET 不校验）\n"
        "探活（不可达不抛异常、可达且端口通才算在线、域名走 TCP 不走 ping）\n"
        "巡检（只在「在线→离线」告警、结果写库、DB 连不上不崩）\n"
        "每日摘要（AI 未启用时不碰数据库）\n"
        "```\n\n"
        "**仍缺**：8 条路由的接口测试（`/logout`、`/delete`、`/api/ai/*` 等）。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：测试 4→5.5、工程化 5→6.5、综合 6.0→6.4")


def update_file_guide():
    p = R / "docs/文件说明.md"
    t = p.read_text(encoding="utf-8")
    if "test_units.py" in t:
        print("  - 文件说明已更新过")
        return
    old = "| `tests/test_api.py` | 22 条接口用例，分三组：`smoke`（部署后必跑）/ `security` / `negative` |"
    new = (
        "| `tests/test_api.py` | 22 条**集成**用例（打真实服务），分组：`smoke` / `security` / `negative` |\n"
        "| `tests/test_units.py` | 31 条**单元**用例（不连库）：脱敏 / 探活 / 巡检告警 / 摘要 / CSRF |\n"
        "| `tests/conftest.py` | 给单测填假配置（app.py 缺 DB_PASSWORD 会拒绝启动，这是有意的安全设计） |\n"
        "| `.github/workflows/ci.yml` | CI：compileall + 单元测试 + 集成测试可收集（不执行） |"
    )
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 文件说明：补了单测 / conftest / CI 三行")


def update_readme():
    p = R / "README.md"
    t = p.read_text(encoding="utf-8")
    if "单元测试" in t:
        print("  - README 已更新过")
        return
    old = "```bash\npip install -r requirements.txt\n\nexport BASE_URL=http://your-host"
    new = ("```bash\npip install -r requirements.txt\n\n"
           "# 单元测试（不连库、不打服务，CI 里跑的就是这些）\n"
           "pytest tests/test_units.py -q\n\n"
           "# 集成测试（要一台部署好的服务 + 真 MySQL）\n"
           "export BASE_URL=http://your-host")
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ README：测试章节补了单元测试入口")


def main():
    update_defects()
    update_eval()
    update_file_guide()
    update_readme()
    return 0


if __name__ == "__main__":
    sys.exit(main())
