# -*- coding: utf-8 -*-
"""统一文档里的「用例数」：全部按 pytest 实际收集数更新。

现在的口径：
    用 pytest --collect-only 数出来的用例数（含 parametrize 展开）。

为什么不用「passed 数」：
    passed 会随 skip 变化（有的用例依赖 ComfyUI / 网络），
    而「收集到的用例数」是稳定的结构指标。

顺带修：文档里 617 / 629 / 632 三种数字并存，统一成一个。
"""
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
PY = r"D:\deepseek文件区\manju\.venv\Scripts\python.exe"


def count_cases() -> int:
    r = subprocess.run([PY, "-m", "pytest", "tests/", "--collect-only", "-q",
                        "-p", "no:warnings", "-p", "no:cacheprovider"],
                       cwd=str(R), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    # pytest 的 -q --collect-only 会输出 "tests/xxx.py: 12" 这样的行
    total = 0
    for line in r.stdout.split("\n"):
        m = re.match(r"^tests/.*\.py:\s*(\d+)$", line.strip())
        if m:
            total += int(m.group(1))
    if total == 0:
        # 兜底：用 "N tests collected" 行
        m = re.search(r"(\d+) tests? collected", r.stdout + r.stderr)
        total = int(m.group(1)) if m else 0
    return total


def main():
    n = count_cases()
    if not n:
        print("  ❌ 数不出用例数")
        return 1
    print("  实测用例数: %d" % n)

    targets = ["README.md", "AGENTS.md", "docs/开发规范.md",
               "docs/架构设计.md", "docs/重构计划.md"]
    changed = 0
    for rel in targets:
        p = R / rel
        if not p.exists():
            continue
        t = p.read_text(encoding="utf-8")
        before = t
        # 只替「N 个用例 / N 用例 / N 个测试用例」这三种写法
        t = re.sub(r"\b(\d{3})\s*个用例", "%d 个用例" % n, t)
        t = re.sub(r"\b(\d{3})\s*用例", "%d 用例" % n, t)
        t = re.sub(r"\b(\d{3})\s*个测试用例", "%d 个测试用例" % n, t)
        if t != before:
            p.write_text(t, encoding="utf-8")
            print("  ✅ %-22s 用例数 → %d" % (rel, n))
            changed += 1
    if not changed:
        print("  所有文档已是最新")
    return 0


if __name__ == "__main__":
    sys.exit(main())
