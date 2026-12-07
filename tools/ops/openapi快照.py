# -*- coding: utf-8 -*-
"""OpenAPI 快照：把接口清单存档，并在改动后对比「路径数 / 操作数 / 具体增减」。

为什么需要：
    AGENTS.md 要求「改路由前后对比 openapi.json 的路径数与操作数（必须一致）」，
    但之前没有任何脚本或存档 —— 只能靠人肉跑测试。
    路由一改、文档忘了同步，就只能等面试官问「你们接口多少」时才发现对不上。

用法：
    python tools/ops/openapi快照.py            # 对比（有差异则 exit 1）
    python tools/ops/openapi快照.py --update   # 重新生成快照
    python tools/ops/openapi快照.py --json     # 机器可读输出

快照文件：docs/openapi_snapshot.json
    只存「路径 + 方法 + operationId」，不存完整 schema ——
    目的是防漂移，不是当 API 文档（文档走 /api/docs）。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAP = ROOT / "docs" / "openapi_snapshot.json"
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")


def current_spec():
    """生成当前 app 的 spec（不启动服务）。"""
    from manju.web import server

    return server.app.openapi()


def normalize(spec):
    """只保留路径/方法/operationId，排序后便于稳定比较。"""
    ops = []
    for path, methods in spec.get("paths", {}).items():
        for method, op in methods.items():
            if method.lower() not in ("get", "post", "put", "patch", "delete"):
                continue
            ops.append({
                "path": path,
                "method": method.lower(),
                "operationId": op.get("operationId", ""),
            })
    ops.sort(key=lambda x: (x["path"], x["method"]))
    return {
        "paths_count": len(spec.get("paths", {})),
        "operations_count": len(ops),
        "operations": ops,
    }


def load_snapshot():
    if not SNAP.exists():
        return None
    return json.loads(SNAP.read_text(encoding="utf-8"))


def save_snapshot(data):
    SNAP.parent.mkdir(parents=True, exist_ok=True)
    SNAP.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def diff(old, new):
    a = {(o["path"], o["method"]): o.get("operationId", "") for o in old["operations"]}
    b = {(o["path"], o["method"]): o.get("operationId", "") for o in new["operations"]}
    added = [k for k in b if k not in a]
    removed = [k for k in a if k not in b]
    renamed = [(k, a[k], b[k]) for k in b if k in a and a[k] != b[k]]
    return added, removed, renamed


def main():
    update = "--update" in sys.argv
    as_json = "--json" in sys.argv

    new = normalize(current_spec())

    if update:
        old = load_snapshot() or {}
        save_snapshot(new)
        print("  ✅ 快照已写入 %s（%d 路径 / %d 操作）"
              % (SNAP.relative_to(ROOT), new["paths_count"], new["operations_count"]))
        if old:
            print("     旧快照：%d 路径 / %d 操作" % (old.get("paths_count", 0),
                                                  old.get("operations_count", 0)))
        return 0

    old = load_snapshot()
    if old is None:
        print("  ⚠️ 还没有快照，先跑一次 --update")
        return 2

    added, removed, renamed = diff(old, new)
    same_count = (old["paths_count"] == new["paths_count"]
                  and old["operations_count"] == new["operations_count"])
    changed = bool(added or removed or renamed)

    if as_json:
        print(json.dumps({
            "paths_count": new["paths_count"],
            "operations_count": new["operations_count"],
            "old_paths_count": old["paths_count"],
            "old_operations_count": old["operations_count"],
            "added": sorted("%s %s" % (m.upper(), p) for p, m in added),
            "removed": sorted("%s %s" % (m.upper(), p) for p, m in removed),
            "renamed": sorted("%s %s: %s → %s" % (m.upper(), p, o, n) for (p, m), o, n in renamed),
        }, ensure_ascii=False, indent=2))
        return 0 if not changed else 1

    print("  快照：%d 路径 / %d 操作" % (old["paths_count"], old["operations_count"]))
    print("  当前：%d 路径 / %d 操作" % (new["paths_count"], new["operations_count"]))
    if not changed:
        print("  ✅ 没有接口增删改" + ("（数量一致）" if same_count else "（但总数变了？）"))
        return 0

    for label, items in (("新增", added), ("删除", removed)):
        for p, m in sorted(items):
            print("  %s  %s %s" % (label, m.upper(), p))
    for (p, m), o, n in sorted(renamed):
        print("  改名  %s %s: %s → %s" % (m.upper(), p, o, n))
    print()
    print("  ⚠️ 接口有变化。确认是有意的之后：")
    print("     ① 同步文档里的端点数（docs/架构设计.md、README.md）")
    print("     ② python tools/ops/openapi快照.py --update")
    return 1


if __name__ == "__main__":
    sys.exit(main())
