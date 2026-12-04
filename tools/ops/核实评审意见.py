# -*- coding: utf-8 -*-
"""核实外部评审（豆包）提出的 22 条问题：逐条给出「真 / 假 / 部分对」+ 实测数字。

为什么要写脚本而不是人工翻：
    这些指控都是「数字对不上」，靠眼睛看一定会漏。
    脚本把每个数字算出来，再和文档里的写法对照，结论才站得住。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
SRC = ROOT / "src" / "manju"


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def count_lines(p: Path) -> int:
    return len(read(p).split("\n"))


def main():
    print("=" * 78)
    print("【一】代码事实")
    print("=" * 78)

    # --- 1. REST 端点真实数量 ---
    server = ROOT / "src" / "manju" / "web" / "server.py"
    srv_txt = read(server)
    routes = re.findall(r'@app\.(get|post|put|delete|patch)\(\s*[\'"]([^\'"]+)', srv_txt)
    other_routes = re.findall(r'@app\.(get|post|put|delete|patch)\(\s*[\'"]', srv_txt)
    print("1) REST 端点（server.py 装饰器）")
    print("   @app.get/post/... 总数: %d" % len(other_routes))
    api = [r for r in routes if r[1].startswith("/api")]
    print("   其中 /api 开头: %d" % len(api))
    print("   去重后的路径数: %d" % len({r[1] for r in routes}))
    print("   判定: 以「装饰器总数」计 = %d" % len(other_routes))

    # --- 2. 编排器行数 ---
    orch = SRC / "core" / "orchestrator.py"
    print()
    print("2) 关键文件行数")
    for f in [orch, server, SRC / "core" / "usage_db.py", SRC / "core" / "cost.py"]:
        if f.exists():
            print("   %-40s %5d 行" % (f.name, count_lines(f)))

    # --- 3. core 模块数 ---
    core = SRC / "core"
    core_py = sorted(core.rglob("*.py"))
    core_py_non_init = [p for p in core_py if p.name != "__init__.py"]
    print()
    print("3) core 模块数")
    print("   .py 文件总数: %d（含子目录）" % len(core_py))
    print("   去掉 __init__.py: %d" % len(core_py_non_init))
    print("   仅 core 直属 .py: %d" % len(list(core.glob('*.py'))))

    # --- 4. docs 数量 ---
    docs = ROOT / "docs"
    doc_files = [p for p in docs.rglob("*") if p.is_file()] if docs.exists() else []
    doc_md = [p for p in doc_files if p.suffix == ".md"]
    print()
    print("4) docs/ 文件数")
    print("   全部文件: %d" % len(doc_files))
    print("   .md 文件: %d" % len(doc_md))
    print("   .docx 文件: %d" % len([p for p in doc_files if p.suffix == ".docx"]))

    # --- 5. 插件实现数 ---
    plug = SRC / "plugins"
    impls = []
    if plug.exists():
        for p in plug.rglob("*.py"):
            if p.name == "__init__.py":
                continue
            impls.append(p)
    print()
    print("5) 插件实现")
    print("   plugins/ 下 .py（不含 __init__）: %d" % len(impls))
    kinds = {}
    for p in impls:
        kinds.setdefault(p.parent.name, []).append(p.name)
    print("   按目录分：")
    for k in sorted(kinds):
        print("       %-16s %2d 个" % (k, len(kinds[k])))

    # 统计「类定义」数（一个文件可能多个实现）
    n_classes = 0
    mock_like = 0
    for p in impls:
        t = read(p)
        cls = re.findall(r'^class\s+(\w+)', t, re.M)
        n_classes += len(cls)
        mock_like += len([c for c in cls if re.match(r'(Mock|Manual|Placeholder|Null|Dummy|Fake)', c)])
    print("   类定义总数: %d（其中 Mock/Manual/Placeholder/Null/Dummy 开头 %d 个）"
          % (n_classes, mock_like))

    # --- 6. 测试数与覆盖率证据 ---
    tests = sorted((ROOT / "tests").rglob("test_*.py")) if (ROOT / "tests").exists() else []
    n_test_def = 0
    n_param = 0
    for p in tests:
        t = read(p)
        n_test_def += len(re.findall(r'^\s*def test_', t, re.M))
        n_param += len(re.findall(r'@pytest\.mark\.parametrize', t))
    cfg_files = [f for f in [ROOT / ".coveragerc", ROOT / "setup.cfg", ROOT / "pyproject.toml",
                             ROOT / "ruff.toml", ROOT / "pytest.ini"]
                 if f.exists()]
    cov_report = list(ROOT.rglob(".coverage*")) + list(ROOT.rglob("htmlcov"))
    print()
    print("6) 测试与覆盖率")
    print("   test_*.py 文件: %d" % len(tests))
    print("   def test_ 函数数: %d" % n_test_def)
    print("   parametrize 装饰器: %d" % n_param)
    print("   配置文件: %s" % [f.name for f in cfg_files])
    print("   覆盖率产物（.coverage/htmlcov）: %d" % len(cov_report))
    pyproj = ROOT / "pyproject.toml"
    if pyproj.exists():
        t = read(pyproj)
        print("   pyproject 里有 [tool.coverage]: %s" % ("[tool.coverage" in t))

    # --- 7. 前端规模 ---
    app_dir = ROOT / "src" / "manju" / "web" / "static" / "app"
    js_files = sorted(app_dir.rglob("*.js")) if app_dir.exists() else []
    print()
    print("7) 前端")
    print("   static/app 下 .js 文件: %d" % len(js_files))
    if js_files:
        total = sum(count_lines(p) for p in js_files)
        print("   总行数: %d" % total)
        entry = app_dir / "main.js"
        if entry.exists():
            print("   入口 main.js 大小: %.2f KB / %d 行"
                  % (entry.stat().st_size / 1024, count_lines(entry)))
    legacy = ROOT / "src" / "manju" / "web" / "static" / "legacy" / "index.html"
    print("   legacy/index.html: %s" % (
        "%.0f KB" % (legacy.stat().st_size / 1024) if legacy.exists() else "不存在"))

    # --- 11. 重复 CSS ---
    css_a = ROOT / "src" / "manju" / "web" / "static" / "css"
    css_b = ROOT / "src" / "manju" / "web" / "static" / "app" / "css"
    print()
    print("11) 重复资源")
    for name, d in [("static/css", css_a), ("app/css", css_b)]:
        if d.exists():
            print("   %-12s %d 个文件, %d 行"
                  % (name, len(list(d.rglob('*.*'))), sum(count_lines(p) for p in d.rglob('*.css'))))

    # --- 12. 重复文档 ---
    print()
    print("12) 文档重复检查")
    for kw in ["架构", "使用", "说明"]:
        hits = [p.name for p in doc_files if kw in p.name]
        if hits:
            print("   含「%s」: %s" % (kw, hits))

    # --- 13. 根目录脚本 ---
    print()
    print("13) 根目录文件")
    root_files = sorted([p for p in ROOT.iterdir() if p.is_file()])
    print("   根目录文件数: %d" % len(root_files))
    bat = [p.name for p in root_files if p.suffix in (".bat", ".cmd")]
    sh = [p.name for p in root_files if p.suffix == ".ps1"]
    print("   .bat/.cmd: %d 个 %s" % (len(bat), bat[:6]))
    print("   .ps1: %d 个" % len(sh))

    # --- 18. 依赖锁定 ---
    print()
    print("18) 依赖锁定")
    for f in ["requirements.txt", "requirements-optional.txt", "requirements.lock",
              "poetry.lock", "uv.lock", "Pipfile.lock"]:
        p = ROOT / f
        if p.exists():
            lines_ = [x for x in read(p).split("\n") if x.strip() and not x.startswith("#")]
            pinned = len([x for x in lines_ if "==" in x])
            print("   %-26s %d 条约束，其中 == 锁定 %d 条" % (f, len(lines_), pinned))

    # --- 19. CI ---
    print()
    print("19) CI 配置")
    ci = ROOT / ".github" / "workflows" / "ci.yml"
    if ci.exists():
        t = read(ci)
        print("   ci.yml %d 行" % count_lines(ci))
        for tool in ["ruff", "pytest", "mypy", "coverage"]:
            print("   含 %-8s: %s" % (tool, tool in t))
        print("   mypy 是否 allow failure / continue-on-error: %s"
              % ("continue-on-error" in t or "|| true" in t))
    # --- 22. k8s ---
    print()
    print("22) k8s 目录")
    k8s = ROOT / "k8s"
    if k8s.exists():
        for p in sorted(k8s.rglob("*")):
            if p.is_file():
                print("   %s (%d 行)" % (p.name, count_lines(p)))


if __name__ == "__main__":
    main()
