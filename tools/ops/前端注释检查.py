# -*- coding: utf-8 -*-
"""前端注释密度检查：frontend/src 下 .vue / .js 的注释行占比。

为什么单独写一个：
    后端有 `注释密度检查.py`（≥8% / docstring ≥60%），但它只扫 Python ——
    前端 18 个页面的注释全靠自觉，容易变成「只有模板没有解释」。
    这个脚本把前端也纳入同一套口径，避免「后端很讲究、前端一片空白」。

口径（和后端保持一致的思路）：
    注释行 = 以 // 开头 + /* */ 块内 + HTML 注释 <!-- -->
    好    ≥ 12%
    一般  8% ~ 12%
    偏少  < 8%
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
SRC = ROOT / "frontend" / "src"


def counts(path: Path):
    """返回 (代码行, 注释行)。只按行首判断，字符串里出现 // 不算注释。"""
    code = cmt = 0
    in_block = False
    for line in path.read_text(encoding="utf-8").split("\n"):
        s = line.strip()
        if not s:
            continue
        if in_block:
            cmt += 1
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("/*"):
            cmt += 1
            if "*/" not in s:
                in_block = True
            continue
        if s.startswith("//") or s.startswith("<!--"):
            cmt += 1
            continue
        code += 1
    return code, cmt


def main():
    files = sorted(list(SRC.rglob("*.vue")) + list(SRC.rglob("*.js")))
    if not files:
        print("  ❌ 没找到 frontend/src 下的文件")
        return 1

    total_code = total_cmt = 0
    bad = []
    print("  文件                     代码  注释   注释率")
    for f in files:
        code, cmt = counts(f)
        total_code += code
        total_cmt += cmt
        rate = cmt / code * 100 if code else 0.0
        print("  %-22s %5d %5d   %5.1f%%" % (f.name, code, cmt, rate))
        # 模板为主的页面允许 5%，纯逻辑文件要求 8%
        floor = 5.0 if f.suffix == ".vue" else 8.0
        if rate < floor:
            bad.append((f.name, rate, floor))

    rate = total_cmt / total_code * 100 if total_code else 0.0
    print()
    print("  合计：代码 %d / 注释 %d → 注释率 %.1f%%" % (total_code, total_cmt, rate))
    if rate >= 12:
        print("  判定：好（≥12%）")
    elif rate >= 8:
        print("  判定：一般（8%~12%）")
    else:
        print("  判定：偏少（<8%）")

    if bad:
        print("\n  低于门槛的文件：")
        for name, r, floor in bad:
            print("    %-22s %.1f%% < %.0f%%" % (name, r, floor))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
