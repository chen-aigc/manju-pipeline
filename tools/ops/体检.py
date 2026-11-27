# -*- coding: utf-8 -*-
"""全面体检：找出还缺什么。

分五类：
    工程规范（打包 / CI / 测试结构 / 类型检查）
    运维（日志轮转 / 监控 / 部署）
    代码（TODO / 硬编码 / 异常处理）
    文档（结构 / 一致性）
    数据（备份 / 完整性）
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju")

print("=" * 72)
print("工程规范")
print("=" * 72)

checks = [
    ("pyproject.toml", ROOT / "pyproject.toml"),
    ("setup.py", ROOT / "setup.py"),
    ("requirements.txt", ROOT / "requirements.txt"),
    ("requirements 带版本锁定", ROOT / "requirements.txt"),
    (".gitignore", ROOT / ".gitignore"),
    ("LICENSE", ROOT / "LICENSE"),
    ("Dockerfile", ROOT / "Dockerfile"),
    ("docker-compose.yml", ROOT / "docker-compose.yml"),
    ("tests/ 目录", ROOT / "tests"),
    ("pytest.ini / setup.cfg", ROOT / "pytest.ini"),
    ("mypy 配置", ROOT / "mypy.ini"),
    (".github/workflows CI", ROOT / ".github"),
    (".git 仓库", ROOT / ".git"),
]
for label, p in checks:
    exists = p.exists()
    mark = "✅" if exists else "❌"
    extra = ""
    if label == "requirements 带版本锁定" and p.exists():
        t = p.read_text(encoding="utf-8", errors="replace")
        lines = [ln.strip() for ln in t.split("\n")
                 if ln.strip() and not ln.startswith("#")]
        pinned = sum(1 for ln in lines if "==" in ln)
        extra = "  (%d/%d 项锁了版本)" % (pinned, len(lines))
    print("  %s %-28s%s" % (mark, label, extra))

print()
print("=" * 72)
print("测试结构")
print("=" * 72)
test_py = list(ROOT.glob("tools/tests/*.py"))
print("  tools/tests/ 里 %d 个测试脚本" % len(test_py))
has_pytest = any("pytest" in f.read_text(encoding="utf-8", errors="replace")
                 for f in test_py)
print("  用 pytest 框架的: %s" % ("有" if has_pytest else "没有（都是独立脚本）"))
has_assert = sum(1 for f in test_py
                 if "assert" in f.read_text(encoding="utf-8", errors="replace"))
print("  含 assert 的: %d 个" % has_assert)

print()
print("=" * 72)
print("运维")
print("=" * 72)
# 日志轮转
log_files = list((ROOT / "logs").glob("*")) if (ROOT / "logs").exists() else []
print("  logs/ 下 %d 个文件" % len(log_files))
big_logs = [f for f in log_files if f.stat().st_size > 10 * 1024 * 1024]
print("  超过 10 MB 的日志: %d 个" % len(big_logs))
if big_logs:
    for f in big_logs[:3]:
        print("    %s  %.1f MB" % (f.name, f.stat().st_size / 1024 / 1024))

# 事件日志大小
events = list((ROOT / "projects").rglob("events.jsonl"))
total_events = sum(f.stat().st_size for f in events) if events else 0
print("  项目事件日志: %d 个文件，共 %.1f MB" % (len(events), total_events / 1024 / 1024))

print()
print("=" * 72)
print("代码")
print("=" * 72)
src = ROOT / "src/manju"
py_files = [f for f in src.rglob("*.py") if "__pycache__" not in str(f)]

# TODO/FIXME
todos = 0
for f in py_files:
    t = f.read_text(encoding="utf-8", errors="replace")
    todos += len(re.findall(r"\b(TODO|FIXME|XXX|HACK)\b", t))
print("  TODO/FIXME: %d 处" % todos)

# 硬编码路径
hardcoded = 0
for f in py_files:
    t = f.read_text(encoding="utf-8", errors="replace")
    hardcoded += len(re.findall(r'["\']D:[\\/]deepseek', t))
print("  硬编码绝对路径: %d 处" % hardcoded)

# 裸 except
bare = 0
for f in py_files:
    t = f.read_text(encoding="utf-8", errors="replace")
    bare += len(re.findall(r"except\s*:", t))
print("  裸 except: %d 处" % bare)

# print 数量
prints = 0
for f in py_files:
    t = f.read_text(encoding="utf-8", errors="replace")
    prints += len(re.findall(r"^\s*print\(", t, re.M))
print("  print 调用: %d 处（生产环境该用 logging）" % prints)

print()
print("=" * 72)
print("文档")
print("=" * 72)
docs = list((ROOT / "docs").glob("*.md"))
print("  docs/ 下 %d 个 md" % len(docs))
# 找过时/日志式文档
stale = [d.name for d in docs
         if any(k in d.name for k in ("改造记录", "进度", "待办", "复盘", "明天"))]
print("  疑似工作日志式文档: %d 个" % len(stale))
for s in stale:
    print("    " + s)

print()
print("=" * 72)
print("数据")
print("=" * 72)
db = ROOT / "projects/.usage.db"
if db.exists():
    print("  账本: %.1f KB" % (db.stat().st_size / 1024))
backups = list((ROOT / "_backup/db").iterdir()) if (ROOT / "_backup/db").exists() else []
srcs = list((ROOT / "_backup/src").iterdir()) if (ROOT / "_backup/src").exists() else []
print("  数据备份: %d 份" % len(backups))
print("  代码快照: %d 份" % len(srcs))
