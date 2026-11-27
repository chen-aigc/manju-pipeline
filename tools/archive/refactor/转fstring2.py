# -*- coding: utf-8 -*-
"""第二遍：处理带宽度/精度修饰的 % 格式化。

思路和第一遍不同——这次不靠"我觉得映射对"，而是靠实测：
    对每个 % 说明符，生成 f-string 候选，
    再用几个典型值分别跑一遍 % 和 f-string，
    输出完全一致才采用。

比如 "%-10s":
    " %-10s" % "abc"      → 'abc       '
    f"{'abc':<10}"        → 'abc       '   ✓ 一致，采用

    "%03d" % 7            → '007'
    f"{7:03d}"            → '007'          ✓ 一致，采用

    "%5s" % "ab"          → '   ab'
    f"{'ab':>5}"          → '   ab'        ✓ 一致（%s 带宽度是右对齐）

    "%5d" % 7             → '    7'
    f"{7:5d}"             → '    7'        ✓ 一致
"""
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju\src\manju")

# 一个完整的 % 说明符：%[-+ 0#]*宽度[.精度]类型
SPEC_FULL_RE = re.compile(
    r"%(?:[-+ 0#]*)(?:\d+)?(?:\.\d+)?[sdrifxXoegc]")

# 拆解
SPEC_PARSE_RE = re.compile(
    r"^%([-+ 0#]*)(\d*)(?:\.(\d+))?([sdrifxXoegc])$")


def spec_to_fmt(spec):
    """把 % 说明符转成 f-string 冒号后的格式说明。失败返回 None。"""
    m = SPEC_PARSE_RE.match(spec)
    if not m:
        return None
    flags, width, prec, conv = m.groups()

    # f-string 不支持 # 旗标（会变成不同的含义），跳过
    if "#" in flags:
        return None

    left = "<" if "-" in flags else None
    sign = "+" if "+" in flags else (" " if " " in flags else None)
    zero = "0" in flags and left is None and width

    # 宽度：如果宽度以 0 开头（如 03），那本身就是零填充
    w = width
    if w.startswith("0") and len(w) > 1:
        zero = True
        w = w[1:]

    if conv in ("s", "r"):
        # %s 带宽度默认右对齐；%-10s 左对齐
        align = left or ">"
        parts = []
        if prec is not None:
            parts.append("." + prec)
        if w:
            return align + w + "".join(parts)
        return "".join(parts) or None

    if conv == "c":
        return None   # %c 罕见，跳过

    # 数值类型
    parts = []
    if sign:
        parts.append(sign)
    if zero:
        parts.append("0")
    if w:
        parts.append(w)
    if prec is not None:
        parts.append("." + prec)

    conv_map = {"d": "d", "i": "d", "f": "f", "e": "e",
                "g": "g", "x": "x", "X": "X", "o": "o"}
    if conv not in conv_map:
        return None

    if left and w:
        parts.insert(0, left)
    parts.append(conv_map[conv])
    s = "".join(parts)
    return s or None


# 每种类型用几个典型值实测
TEST_VALUES = {
    "s": ["abc", "", "中文字符", "x"],
    "r": ["abc", 123],
    "d": [0, 7, -7, 123456, -1],
    "i": [0, 7, -7],
    "f": [0.0, 3.14159, -2.5, 1234567.891],
    "e": [0.0, 3.14159, -1234.5],
    "g": [0.0, 3.14159, 1234567.891],
    "x": [0, 255, 4095],
    "X": [0, 255, 4095],
    "o": [0, 8, 511],
}


def verify(spec, fmtspec):
    """用典型值对比 % 和 f-string 的输出，全部一致才算通过。"""
    conv = spec[-1]
    values = TEST_VALUES.get(conv)
    if not values:
        return False

    for v in values:
        try:
            a = (spec % v)
        except Exception:  # noqa: BLE001
            return False
        try:
            b = format(v, fmtspec)
        except Exception:  # noqa: BLE001
            return False
        if a != b:
            return False
    return True


def escape_for_source(s):
    """把字符串值里的特殊字符转义回源码写法。

    为什么需要：
        ast 给的 Constant.value 是「解析后的值」。源码里写 "a\\nb" 的，
        value 里就是两个字符 'a' '\\' 'n' 'b'；源码里写 "a\nb" 的，
        value 里是真实的换行符。
        直接把这些值拼进 f-string 源码，真实换行符会半路断掉字符串。

    另一个常见来源：隐式字符串连接
        ("第一行\\n"
         "第二行\\n"
         "第三行 %r" % x)
        AST 把前三个合并成一个 Constant，value 里含两个真实换行符。
        不转义就会写出跨行的 f-string，语法直接崩。
    """
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
    return "".join(out)


def convert_fmt(fmt, args):
    """转成 f-string 正文。失败返回 None。"""
    if "%(" in fmt:
        return None

    specs = list(SPEC_FULL_RE.finditer(fmt))
    if len(specs) != len(args):
        return None

    out = []
    last = 0
    for m, arg in zip(specs, args):
        spec = m.group(0)

        # 表达式安全检查
        s = (arg or "").strip()
        if not s or "\\" in s or "\n" in s:
            return None

        chunk = escape_for_source(fmt[last:m.start()].replace("%%", "%"))
        chunk = chunk.replace("{", "{{").replace("}", "}}")
        out.append(chunk)

        if spec == "%r":
            out.append("{" + s + "!r}")
        elif spec == "%s":
            out.append("{" + s + "}")
        elif spec == "%d" or spec == "%i":
            out.append("{" + s + "}")
        else:
            fs = spec_to_fmt(spec)
            if fs is None:
                return None
            if not verify(spec, fs):
                return None
            out.append("{" + s + ":" + fs + "}")

        last = m.end()

    tail = escape_for_source(fmt[last:].replace("%%", "%"))
    tail = tail.replace("{", "{{").replace("}", "}}")
    out.append(tail)
    body = "".join(out)

    # 引号选择
    if '"' not in body:
        q = '"'
    elif "'" not in body:
        q = "'"
    else:
        return None

    return "f" + q + body + q


def byte_to_char_col(line, byte_col):
    if byte_col <= 0:
        return 0
    raw = line.encode("utf-8")
    if byte_col >= len(raw):
        return len(line)
    return len(raw[:byte_col].decode("utf-8", errors="ignore"))


def process_file(path, dry_run=False):
    raw_bytes = path.read_bytes()
    has_bom = raw_bytes[:3] == b"\xef\xbb\xbf"
    src = path.read_text(encoding="utf-8-sig")

    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return 0, "语法错误: %s" % e

    lines = src.split("\n")
    per_line = {}

    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
            continue
        left = node.left
        if not (isinstance(left, ast.Constant) and isinstance(left.value, str)):
            continue
        if node.lineno != node.end_lineno:
            continue

        if isinstance(node.right, ast.Tuple):
            args = []
            ok = True
            for e in node.right.elts:
                seg = ast.get_source_segment(src, e)
                if seg is None:
                    ok = False
                    break
                args.append(seg)
            if not ok:
                continue
        else:
            seg = ast.get_source_segment(src, node.right)
            if seg is None:
                continue
            args = [seg]

        new_src = convert_fmt(left.value, args)
        if new_src is None:
            continue

        try:
            ast.parse(new_src, mode="eval")
        except SyntaxError:
            continue

        line = lines[node.lineno - 1]
        sc = byte_to_char_col(line, node.col_offset)
        ec = byte_to_char_col(line, node.end_col_offset)
        seg = line[sc:ec] if 0 <= sc < ec <= len(line) else ""
        if not seg or seg[0] not in "'\"":
            continue

        per_line.setdefault(node.lineno, []).append((sc, ec, new_src))

    if not per_line:
        return 0, ""

    clean = {}
    for lineno, items in per_line.items():
        items.sort(key=lambda x: x[0])
        overlap = any(items[i][1] > items[i + 1][0]
                      for i in range(len(items) - 1))
        if overlap:
            continue
        clean[lineno] = items

    if not clean:
        return 0, ""

    changed = 0
    for lineno, items in clean.items():
        line = lines[lineno - 1]
        for (sc, ec, new_src) in sorted(items, key=lambda x: -x[0]):
            line = line[:sc] + new_src + line[ec:]
            changed += 1
        lines[lineno - 1] = line

    new_text = "\n".join(lines)

    try:
        ast.parse(new_text)
    except SyntaxError as e:
        return 0, "转换后语法错误（已跳过）: %s" % e

    if not dry_run:
        if has_bom:
            path.write_text(new_text, encoding="utf-8-sig")
        else:
            path.write_text(new_text, encoding="utf-8")

    return changed, ""


def rel_of(f):
    try:
        return f.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:  # noqa: BLE001
        return str(f)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    targets = sorted(f for f in ROOT.rglob("*.py")
                     if "__pycache__" not in str(f))

    total = 0
    touched = 0
    failed = []
    for f in targets:
        n, err = process_file(f, dry_run=args.dry_run)
        if err:
            failed.append((rel_of(f), err))
            continue
        if n:
            total += n
            touched += 1
            print("  %-46s %4d 处" % (rel_of(f), n))

    print()
    print("=" * 60)
    print("%s 合计 %d 处，涉及 %d 个文件"
          % ("[试运行]" if args.dry_run else "[已改]", total, touched))
    if failed:
        print("跳过的文件 %d 个" % len(failed))
        for name, err in failed[:5]:
            print("  %s: %s" % (name, err))


if __name__ == "__main__":
    main()
