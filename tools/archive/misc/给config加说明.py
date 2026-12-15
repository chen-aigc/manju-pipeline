# -*- coding: utf-8 -*-
"""给 config.py 补详细的模块说明。

它是 3 万行项目的配置中心，原来只有一句「从 .env 读取，带默认值」，
新来的人不知道：
    · 优先级是什么
    · 有哪些分组
    · 改配置该改哪
"""
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\config.py")
t = P.read_text(encoding="utf-8")

OLD = '''"""全局配置：从 .env 读取，带默认值。"""'''

NEW = '''"""全局配置中心。

## 优先级

    环境变量（已有） > .env 文件 > 代码里的默认值

`_load_env()` 用 `os.environ.setdefault()` 注入，所以：
    · 命令行 `$env:SCRIPT_PROVIDER="mock"` 会盖过 .env
    · 测试脚本可以临时改环境变量，不动 .env
    · 没配的项走代码默认值

## 分组（按改的频率）

    · 路径类        ROOT / PROJECTS_DIR / ASSETS_DIR
    · 插件选择      SCRIPT_PROVIDER / IMAGE_PROVIDER / VIDEO_PROVIDER / ...
    · 出图视频      IMAGE_GEN_SIZE / OUTPUT_RESOLUTION / 各模型名和价格
    · 成本控制      *_BUDGET / COST_ALERT / DAILY_COST_LIMIT_YUAN
    · 熔断          CIRCUIT_MAX_FAILS / CIRCUIT_MAX_COST_YUAN
    · HTTP 限流     HTTP_RATE_API / HTTP_RATE_HEALTH / HTTP_RATE_LOGIN
    · 多机上报      SPEND_REPORT_URL / SPEND_NODE_NAME / SPEND_REPORT_KEY
    · 备份          （在 core/backup.py 里，默认保留 7 份）
    · 调色          GRADE_STRENGTH（0 = 不调色，成片阶段能省 100 秒）

## 改配置的两种方式

1. **界面上改**（推荐）
   设置页 → 改 → 保存。会写回 `.env` 并热更新当前进程。
   只有 `server.py` 里 `EDITABLE` 白名单中的项能这么改。

2. **手工改 .env**
   改完重启服务。适合改不在白名单里的项（比如 SPEND_REPORT_KEY）。

## 注意

    · 有些配置改了要重启才生效（界面会提示）
    · 价格类配置（*_PRICE）改了会影响成本统计，历史数据不会自动重算
    · 密鑰类（*_KEY / *TOKEN）不该进版本库，`.env` 已在 .gitignore
"""'''

if "全局配置中心" in t:
    print("  ⏭ 已改过")
elif OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ config.py 加了详细模块说明")
else:
    print("  ❌ 没匹配到")

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
