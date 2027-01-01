# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 4 步：把账本类路由（spend / usage / alerts）搬到 routers/ledger.py。

为什么用「生成器」而不是手抄：
    这一组有 15 个路由、分散在文件两处（2,197 行与 4,180 行）。
    手抄容易漏函数体或漏 import。
    脚本按「装饰器 → 下一个顶层声明」整段搬运，只改 @app → @router，
    函数体原样保留；然后自动补 import 头，再靠 pytest 兜底验证。

搬运范围：
    /api/spend           账本总览
    /api/spend/{job_id}  单任务明细
    /api/spend/{job_id}/{shot_id}  单镜头明细
    /api/usage           用量查询
    /api/usage/summary   用量聚合
    /api/usage/report    多机上报（子机器调用）
    /api/usage/report/status
    /api/usage/export.xlsx
    /api/alerts          告警列表 / 清空
    /api/alerts/ack|mute|config|test|budget
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SERVER = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web\server.py")
ROUTER = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web\routers\ledger.py")

PREFIXES = ("/api/spend", "/api/usage", "/api/alerts")


def extract(t: str):
    """抽出所有匹配前缀的路由块，返回 (新文件内容, 块列表)。"""
    blocks = []
    out = t
    pattern = re.compile(r'@app\.(get|post|put|delete|patch)\(\s*[\'"]([^\'"]+)[\'"]')
    while True:
        m = next((x for x in pattern.finditer(out)
                  if any(x.group(2).startswith(p) for p in PREFIXES)), None)
        if not m:
            break
        start = m.start()
        end_m = re.search(r"\n\n\n(?=@app\.|def |class |# ----)", out[m.end():])
        if not end_m:
            raise SystemExit("找不到块结尾: %s" % m.group(2))
        end = m.end() + end_m.start()
        blocks.append(out[start:end])
        out = out[:start] + out[end:]
    return out, blocks


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    t, blocks = extract(t)
    # 改装饰器
    body = []
    for b in blocks:
        body.append(re.sub(r"@app\.", "@router.", b, count=1))
        print("  ✅ 搬走 %s" % re.search(r'@router\.\w+\(\s*[\'"]([^\'"]+)', body[-1]).group(1))

    header = '''# -*- coding: utf-8 -*-
"""账本与告警路由：成本查询 / 用量聚合 / 多机上报 / 告警。

从 server.py 搬来（第 4 步）。这一组的特点：
    · 主要读 SQLite 用量库（core/usage_db.py）与成本模块（core/cost.py）
    · 唯一的写接口是 /api/usage/report（多机上报，靠 SPEND_REPORT_KEY 鉴权）
    · 告警配置落在内存里，所以状态局部在本模块

为什么不改逻辑：
    账本已经有两套测试盯着（test_usage_db 15 个 / test_cost 11 个），
    这里的搬运只改 HTTP 层归属，不动记账逻辑。
"""
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

from ..paths import PROJECTS
from ..state import manager

router = APIRouter()

'''

    ROUTER.write_text(header + "\n\n".join(body) + "\n", encoding="utf-8")
    print()
    print("  新模块行数: %d" % len(ROUTER.read_text(encoding='utf-8').split("\n")))

    # 注册 router
    anchor = "app.include_router(auth_router)\n"
    t = t.replace(anchor,
                  anchor
                  + "\n# ---- 路由：账本与告警\n"
                  + "from .routers.ledger import router as ledger_router  # noqa: E402\n"
                  + "app.include_router(ledger_router)\n",
                  1)

    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
