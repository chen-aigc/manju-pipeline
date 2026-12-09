# -*- coding: utf-8 -*-
"""统计当前事实数字（接口/插件/页面/测试/代码行），供更新文档使用。

为什么写这个脚本：
    文档里的数字（139 个接口、54 个实现、709 个测试、37,402 行）散落在
    README / 架构设计 / 安装说明 / AGENTS.md 好几处，手改容易漏。
    这个脚本把「代码实测值」一次打出来，照着改就行。
    （tests/test_docs_consistency.py 会兜住接口数和插件数，其他数字靠自己对上）

用法：
    python tools/ops/统计事实.py
"""
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def main() -> None:
    from manju.web.server import app  # noqa: E402  应用装配在这里

    schema = app.openapi()
    paths = list(schema.get("paths") or {})
    ops = sum(len([m for m in v if m.lower() in ("get", "post", "put", "delete", "patch")])
              for v in (schema.get("paths") or {}).values())
    print("  REST 路径数:", len(paths))
    print("  REST 操作数:", ops)

    from manju.plugins import registry as reg  # noqa: E402

    reg.load_all(force=True)
    snap = reg.registry_snapshot()
    print("  插件种类:", len(snap), "实现总数:", sum(len(v) for v in snap.values()))

    py = list((ROOT / "src").rglob("*.py"))
    lines = sum(len(p.read_text(encoding="utf-8", errors="replace").splitlines()) for p in py)
    print("  Python 文件:", len(py), "行数:", lines)

    print("  Vue 页面:", len(list((ROOT / "frontend/src/views").glob("*.vue"))))

    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q",
                        "-p", "no:warnings"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(ROOT))
    total = 0
    files = 0
    for ln in (r.stdout or "").splitlines():
        m = re.match(r"^tests/(\S+):\s*(\d+)$", ln.strip())
        if m:
            files += 1
            total += int(m.group(2))
    print("  测试文件:", files, "用例:", total)


if __name__ == "__main__":
    main()
