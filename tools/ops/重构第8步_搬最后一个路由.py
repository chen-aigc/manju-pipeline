# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""最后一步：把 server.py 里剩下的 /api/audit/{name}/{chapter} 也搬走。

搬去哪：routers/history.py
    它读三份报告（consistency_report / cluster_audit / contact_sheet），
    和「审核 / 状态体检」同属「质量」域，放在 history.py 最合适。

搬完 server.py 里就只剩：
    app 创建、三个中间件、startup 备份、include_router、serve()
—— 也就是「装配层」，正好符合重构计划里写的目标形态。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 重构工具 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_refactor")
SERVER = R / "src/manju/web/server.py"
HISTORY = R / "src/manju/web/routers/history.py"


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    t, blocks = T.cut_routes(t, ("/api/audit",))
    if not blocks:
        print("  没有可搬的 audit 路由（可能已搬过）")
        return 0
    body = "\n\n".join(T.fix_rel_imports(T.to_router(b)) for b in blocks)
    body = body.replace("PROJECTS /", "projects_dir() /")

    ht = HISTORY.read_text(encoding="utf-8").rstrip("\n")
    ht += "\n\n" + body + "\n"
    # history.py 需要 JSONResponse / FileResponse 之外的东西，交给缺导入检查兜底
    HISTORY.write_text(ht, encoding="utf-8")
    print("  ✅ /api/audit 迁到 routers/history.py（%d 块）" % len(blocks))

    SERVER.write_text(t, encoding="utf-8")
    print("  server.py: %d → %d 行" % (orig, len(t.split("\n"))))
    print("  剩余 @app 装饰器: %d" % t.count("@app."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
