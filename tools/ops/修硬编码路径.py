# -*- coding: utf-8 -*-
"""修 9 处硬编码绝对路径。

问题：
    headlock/ 里写死了 D:\\deepseek文件区\\manju\\_头锁校验 这种路径。
    换台机器、换个目录，这套代码直接跑不了。

修法：
    改成 Path(config.ROOT) / "_头锁校验"。
    config.ROOT 是从 __file__ 推出来的项目根目录，换机器自动适应。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path(r"D:\deepseek文件区\manju\src\manju")
HEADLOCK = SRC / "headlock"

# 硬编码前缀
PREFIX_RE = re.compile(r"""r?["']D:\\deepseek文件区\\manju\\([^"']+)["']""")

print("=" * 70)
print("修硬编码绝对路径")
print("=" * 70)

fixed_files = 0
fixed_paths = 0

for f in sorted(HEADLOCK.glob("*.py")):
    t = f.read_text(encoding="utf-8")
    original = t

    # 1. 确认有硬编码
    if not PREFIX_RE.search(t):
        continue

    # 2. 检查有没有 import config
    has_config = bool(re.search(
        r"from\s+\.\.\s+import\s+.*\bconfig\b|"
        r"from\s+\.\.\.\s+import\s+.*\bconfig\b|"
        r"from\s+manju\s+import\s+.*\bconfig\b", t))

    if not has_config:
        # 在第一个 from ... import 之后插入
        m = re.search(r"^(from\s+[^\n]+\n)", t, re.M)
        if m:
            insert_at = m.end()
            t = t[:insert_at] + "from .. import config\n" + t[insert_at:]
        else:
            # 没有 import，插在文件头部注释后
            lines = t.split("\n")
            insert_at = 0
            for i, ln in enumerate(lines):
                if ln.startswith(("import ", "from ")):
                    insert_at = i
                    break
            lines.insert(insert_at, "from .. import config")
            t = "\n".join(lines)

    # 3. 替换路径
    def repl(m):
        global fixed_paths
        rest = m.group(1)
        fixed_paths += 1
        return 'str(Path(config.ROOT) / "%s")' % rest

    t = PREFIX_RE.sub(repl, t)

    # 4. 确保 Path 导入
    if "from pathlib import Path" not in t:
        t = "from pathlib import Path\n" + t

    if t != original:
        f.write_text(t, encoding="utf-8")
        fixed_files += 1
        print("  ✅ %s" % f.name)

print()
print("  修了 %d 个文件，%d 处路径" % (fixed_files, fixed_paths))

# 编译检查
import py_compile
bad = []
for f in HEADLOCK.glob("*.py"):
    try:
        py_compile.compile(str(f), doraise=True)
    except Exception as exc:  # noqa: BLE001
        bad.append((f.name, str(exc)[:150]))
if bad:
    for n, e in bad:
        print("  ❌ %s: %s" % (n, e))
else:
    print("  ✅ headlock 全部编译通过")

# 复查
left = 0
for f in SRC.rglob("*.py"):
    if "__pycache__" in str(f):
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    left += len(re.findall(r'["\']D:[\\/]deepseek', t))
print("  剩余硬编码: %d 处" % left)
