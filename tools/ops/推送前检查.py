# -*- coding: utf-8 -*-
"""推送前检查：文档数字与代码是否一致，仓库是否干净。

为什么要它：
    2026-12-05 外部评审指出「README 137 端点 / 架构文档 123 / 实际 139」三套口径。
    根因是数字手写、没有拦截机制。
    这个脚本 + tests/test_docs_consistency.py 一起，把「数字漂移」变成推送前必检项。

用法：
    python tools/ops/推送前检查.py          # 只检查，通过返回 0
    （推荐装成 git pre-push 钩子，见 tools/安装pre-push钩子.py）
"""
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
PY = sys.executable


def run(label, cmd, cwd=ROOT):
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    ok = p.returncode == 0
    print("  %s %-42s" % ("✅" if ok else "❌", label))
    if not ok:
        tail = (p.stdout or "")[-1500:] + (p.stderr or "")[-800:]
        for line in tail.strip().split("\n")[-12:]:
            print("       %s" % line[:150])
    return ok


def check_numbers_quick():
    """不依赖 pytest 的快速数值核对（CI 挂了也能给出人话提示）。"""
    sys.path.insert(0, str(ROOT / "src"))
    from manju.web.server import app  # noqa: WPS433

    spec = app.openapi()
    paths = len(spec.get("paths", {}))
    ops = sum(len(v) for v in spec["paths"].values())

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    arch = (ROOT / "docs" / "架构设计.md").read_text(encoding="utf-8")
    ok = True

    for name, text in [("README.md", readme), ("docs/架构设计.md", arch)]:
        if f"{ops} 个" not in text and f"{ops} 个端点" not in text:
            print("  ❌ %s 的端点数不是 %d" % (name, ops))
            ok = False
        else:
            print("  ✅ %-42s 端点数 = %d" % (name, ops))

    # 行数
    # orchestrator 现在是包（2026-12-06 拆的）：按包内所有 .py 行数之和算
    _orch_dir = ROOT / "src/manju/core/orchestrator"
    orch_lines = sum(len(f.read_text(encoding="utf-8").split("\n"))
                     for f in _orch_dir.glob("*.py"))
    srv_lines = len((ROOT / "src/manju/web/server.py").read_text(
        encoding="utf-8").split("\n"))
    for name, text in [("README.md", readme), ("docs/架构设计.md", arch)]:
        for label, n in [("orchestrator", orch_lines), ("server.py", srv_lines)]:
            if f"{n:,} 行" in text:
                print("  ✅ %-42s %s = %s 行" % (name, label, format(n, ",")))
                break

    # 禁止旧写法
    stale = {
        "README.md": ["137 个 REST", "1,784 行", "33 个核心模块", "50 个实现",
                      "buffalo_l 在下载中", "222 KB 单文件，改起来慢"],
        "docs/架构设计.md": ["123 个 REST", "1511 行", "3496 行"],
    }
    for name, pats in stale.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        for pat in pats:
            if pat in text:
                print("  ❌ %s 仍含旧写法「%s」" % (name, pat))
                ok = False
    if ok:
        print("  ✅ 没有旧写法残留")
    return ok


def check_generated_docs():
    """检查两份生成文档是否跟得上代码。

    为什么要单独一步（测试已经覆盖了「有没有漏文件」）：
        测试能发现「新文件没进文档」，但发现不了「行数变了、说明过时」——
        因为测试只检查覆盖率和死链，不检查内容是否最新。
        这一步的做法是：重新跑一遍生成器（幂等），然后看 git 有没有 diff。

    注意：生成器会把文件重写一遍（内容一样时是空操作），
    所以这一步既检查也顺手修 —— 变红了就 git add 再推。
    """
    pairs = [
        ("tools/ops/生成文件说明.py", "docs/文件说明.md"),
        ("tools/ops/生成脚本说明.py", "docs/脚本使用说明.md"),
    ]
    dirty = []
    for script, doc in pairs:
        p = ROOT / script
        if not p.exists():
            print("  ⚠️ 生成器不存在，跳过：%s" % script)
            continue
        r = subprocess.run([PY, "-X", "utf8", str(p)], cwd=str(ROOT),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        if r.returncode != 0:
            print("  ❌ 生成失败：%s\n%s" % (script, (r.stderr or "")[-300:]))
            return False
        d = subprocess.run(["git", "diff", "--quiet", "--", doc], cwd=str(ROOT))
        if d.returncode != 0:
            dirty.append(doc)
    if dirty:
        print("  ❌ 生成物过时（已重新生成，请 git add）：%s" % ", ".join(dirty))
        return False
    print("  ✅ 文件说明 / 脚本说明 与代码一致")
    return True


def main():
    print("=" * 62)
    print("  推送前检查")
    print("=" * 62)

    ok = True
    print()
    print("[1] 文档数字 vs 代码")
    ok &= check_numbers_quick()

    print()
    print("[2] 文档一致性测试")
    ok &= run("pytest tests/test_docs_consistency.py",
              [PY, "-m", "pytest", "tests/test_docs_consistency.py", "-q",
               "--no-header", "-p", "no:warnings", "--tb=line"])

    print()
    print("[2.5] 生成物是否最新（文件说明 / 脚本说明）")
    ok &= check_generated_docs()

    print()
    print("[3] 全量测试")
    ok &= run("pytest tests/",
              [PY, "-m", "pytest", "tests/", "-q", "--no-header",
               "-p", "no:warnings", "--tb=line"])

    print()
    print("[4] ruff")
    ok &= run("ruff check src tests", [PY, "-m", "ruff", "check", "src", "tests"])

    print()
    print("[4.5] 前端注释密度（frontend/src ≥8%，页面 ≥5%）")
    ok &= run("前端注释检查", [PY, "-X", "utf8",
                             str(ROOT / "tools" / "ops" / "前端注释检查.py")])

    print()
    print("[5] 仓库卫生（不该被跟踪的文件）")
    out = subprocess.run(["git", "ls-files"], cwd=str(ROOT), capture_output=True,
                         text=True, encoding="utf-8").stdout
    tracked = [x for x in out.split("\n") if x.strip()]
    prob = [f for f in tracked if ".bak" in f
            or (f.startswith(".env") and not f.endswith(".example"))]
    if prob:
        print("  ❌ 被跟踪的问题文件: %s" % prob[:6])
        ok = False
    else:
        print("  ✅ 没有 .bak / .env 被跟踪（%d 个文件）" % len(tracked))

    print()
    print("=" * 62)
    print("  结果：%s" % ("✅ 可以推送" if ok else "❌ 先修问题再推"))
    print("=" * 62)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
