# -*- coding: utf-8 -*-
"""修几个简单的 mypy 类型注解问题。

不追求把 35 个错误全修完（大部分是第三方库 stub 不精确），
只修「注解写错了」这类：
    · path: Path = None          → path: Path | None = None
    · video: Path = None         → video: Path | None = None
    · _wrapped = set()           → _wrapped: set = set()
    · _EmbeddingBase = object    → 加 type: ignore
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
SRC = ROOT / "src/manju"

fixed = 0


def patch(rel, pattern, repl, label, count=0):
    """count=0 表示替换所有匹配。"""
    global fixed
    p = SRC / rel
    if not p.exists():
        print("  ⚠️ 文件不存在:", rel)
        return
    t = p.read_text(encoding="utf-8")
    new, n = re.subn(pattern, repl, t, count=count)
    if n:
        p.write_text(new, encoding="utf-8")
        fixed += n
        print("  ✅ %-32s %s（%d 处）" % (rel, label, n))
    else:
        print("  ⏭ %-32s %s（没匹配到）" % (rel, label))


print("=" * 70)
print("修简单类型注解问题")
print("=" * 70)

# ---- 1. base.py 的 Path = None ----
patch("plugins/base.py", r"(\w+): Path = None", r"\1: Path | None = None",
      "Path = None → Path | None = None")

# ---- 2. monitor.py 的 _wrapped = set() ----
patch("plugins/monitor.py", r"^_wrapped = set\(\)$", "_wrapped: set = set()",
      "_wrapped 加注解")

# ---- 3. registry.py 的 _EmbeddingBase = object ----
p = SRC / "plugins/registry.py"
if p.exists():
    t = p.read_text(encoding="utf-8")
    if "_EmbeddingBase = object" in t and "# type: ignore" not in t.split(
            "_EmbeddingBase = object")[1][:60]:
        t = t.replace(
            "    _EmbeddingBase = object",
            "    _EmbeddingBase = object  # type: ignore[misc,assignment]",
            1)
        p.write_text(t, encoding="utf-8")
        fixed += 1
        print("  ✅ %-32s type: ignore" % "plugins/registry.py")

print()
print("  共修 %d 处" % fixed)

# 编译检查
import py_compile
bad = []
for rel in ("plugins/base.py", "plugins/monitor.py", "plugins/registry.py"):
    p = SRC / rel
    if p.exists():
        try:
            py_compile.compile(str(p), doraise=True)
        except Exception as exc:  # noqa: BLE001
            bad.append((rel, str(exc)[:120]))
print("  ✅ 编译通过" if not bad else "  ❌ %s" % bad)
