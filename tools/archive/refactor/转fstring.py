# -*- coding: utf-8 -*-
"""把 "%s" % x 和 "%s-%s" % (a, b) 转成 f-string。

用法：
    python tools/转fstring.py --dry-run          只看会改哪些，不写文件
    python tools/转fstring.py --file <路径>      只改一个文件
    python tools/转fstring.py --revert <备份目录> 从备份恢复

安全策略：
    · 只处理「左侧是字面量字符串、右侧是恰好对应的变量/元组」的 BinOp(%)
    · 拼接出来的动态格式串（"a" + x % y）一律跳过
    · 格式串里含 %(name)s 的跳过（字典格式）
    · 同一行有嵌套格式化时，因为位置重叠一律跳过该行
    · 改完对每个文件做 ast.parse 校验，失败就回滚这一个文件
    · 跳过 docstring / 注释（AST 里本来就不是字符串常量表达式，天然跳过）

关键实现点（第一版栽在这）：
    ast 给的 lineno/col_offset 是相对于原始源码的。同一行里有多处替换时，
    从前改会让后面的列号失效。所以同一行的替换必须按列号从大到小做，
    而且必须保证这些区间互不重叠——嵌套的 % 格式化区间会嵌套，
    这时倒序替换也是错的，直接整行跳过。
"""
import argparse
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju\src\manju")

SPEC_RE = re.compile(r"%(?:[-+ 0#]*\d*(?:\.\d+)?[sdrifxXoegc])")


def can_be_expr(expr_src):
    """能否安全放进 f-string 的 {} 里。"""
    s = expr_src.strip()
    if not s:
        return False
    # f-string 表达式里不能有反斜杠（Python 3.12 之前）
    if "\\" in s:
        return False
    # 不含换行（跨行表达式自己处理不了）
    if "\n" in s:
        return False
    return True


def pick_quote(body):
    """选一个正文里没出现的引号。"""
    if '"' not in body:
        return '"'
    if "'" not in body:
        return "'"
    return None


def convert_fmt(fmt, args):
    """格式串 + 参数源码列表 → f-string 正文。失败返回 None。"""
    if "%(" in fmt:
        return None

    specs = list(SPEC_RE.finditer(fmt))
    if len(specs) != len(args):
        return None

    out = []
    last = 0
    for m, arg in zip(specs, args):
        if not can_be_expr(arg):
            return None

        chunk = fmt[last:m.start()].replace("%%", "%")
        chunk = chunk.replace("{", "{{").replace("}", "}}")
        out.append(chunk)

        spec = m.group(0)[1:]          # 去掉 %
        conv = spec[-1]
        mods = spec[:-1]

        if conv == "r":
            # !r 转换
            if mods:
                return None            # %-10r 这种少见到不值得处理
            out.append("{" + arg + "!r}")
        elif conv in ("s", "d", "i"):
            # %s 和 %d 在 f-string 里都用默认格式；整数宽度用 :>N 不通用，跳过带修饰的
            if mods:
                return None
            out.append("{" + arg + "}")
        elif conv == "f":
            out.append("{" + arg + ":" + mods + "f}")
        elif conv in ("x", "X", "o", "e", "g"):
            out.append("{" + arg + ":" + mods + conv + "}")
        else:
            return None

        last = m.end()

    tail = fmt[last:].replace("%%", "%")
    tail = tail.replace("{", "{{").replace("}", "}}")
    out.append(tail)
    return "".join(out)


def byte_to_char_col(line, byte_col):
    """把 AST 给的 UTF-8 字节列号换成字符串字符列号。

    为什么需要这层转换（第一版栽在这）：
        CPython 的 col_offset / end_col_offset 是从 UTF-8 编码后的字节数算的，
        不是字符数。只要这一行里有中文，两个值就不一样——
        一个汉字占 3 字节，end_col_offset 会偏大到把后面的括号一起吞进去：

            raise IOError("写入校验失败：%s（%s）" % (a, b))
                        ^ col=14（对，纯 ASCII 前缀）
                                                    ^ end=56（字符只要 39 个位置）

        用字符列号切片，得到的是 '"...%s）" % (a, b))'——多一个右括号，
        替换后整行语法错误。所以必须换算。
    """
    if byte_col <= 0:
        return 0
    raw = line.encode("utf-8")
    if byte_col >= len(raw):
        return len(line)
    # 截断到合法字节边界再解码，得到字符数
    try:
        return len(raw[:byte_col].decode("utf-8", errors="ignore"))
    except Exception:  # noqa: BLE001
        return byte_col


def process_file(path, dry_run=False):
    """返回 (改动数, 错误信息)。失败时改动数为 0。"""
    raw_bytes = path.read_bytes()
    has_bom = raw_bytes[:3] == b"\xef\xbb\xbf"
    src = path.read_text(encoding="utf-8-sig")

    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return 0, "语法错误: %s" % e

    lines = src.split("\n")

    # 收集每行的替换区间: line -> [(start_col, end_col, new_src)]
    per_line = {}

    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
            continue
        left = node.left
        if not (isinstance(left, ast.Constant) and isinstance(left.value, str)):
            continue
        # 跨行表达式跳过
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

        body = convert_fmt(left.value, args)
        if body is None:
            continue
        q = pick_quote(body)
        if q is None:
            continue

        new_src = "f" + q + body + q
        try:
            ast.parse(new_src, mode="eval")
        except SyntaxError:
            continue

        line = lines[node.lineno - 1]
        sc = byte_to_char_col(line, node.col_offset)
        ec = byte_to_char_col(line, node.end_col_offset)

        # 再校验一次：切出来的片段必须以引号开头（说明位置对了）
        seg = line[sc:ec] if 0 <= sc < ec <= len(line) else ""
        if not seg or seg[0] not in "'\"":
            continue

        per_line.setdefault(node.lineno, []).append((sc, ec, new_src))

    if not per_line:
        return 0, ""

    # 检查同一行内区间是否重叠（嵌套的 % 格式化）
    clean = {}
    for lineno, items in per_line.items():
        items.sort(key=lambda x: x[0])
        overlap = False
        for i in range(len(items) - 1):
            if items[i][1] > items[i + 1][0]:
                overlap = True
                break
        if overlap:
            continue
        clean[lineno] = items

    if not clean:
        return 0, ""

    changed = 0
    for lineno, items in clean.items():
        line = lines[lineno - 1]
        # 从右往左替换，保证左侧列号仍然有效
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
    """尽量显示成相对路径，失败就显示原样。

    别用 f.relative_to(ROOT) 硬转 —— 用 --file 传相对路径时会抛
    ValueError（不是 ROOT 的子路径），整个脚本崩在最后一行打印上，
    而文件其实已经改完了。
    """
    try:
        return f.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:  # noqa: BLE001
        return str(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--file", default="")
    ap.add_argument("--revert", default="", help="从备份目录恢复")
    args = ap.parse_args()

    if args.revert:
        bak = Path(args.revert) / "src" / "manju"
        if not bak.exists():
            bak = Path(args.revert) / "manju"
        if not bak.exists():
            print("❌ 备份目录里找不到 src/manju: %s" % args.revert)
            return 1
        import shutil
        n = 0
        for f in bak.rglob("*.py"):
            if "__pycache__" in str(f):
                continue
            rel = f.relative_to(bak)
            dst = ROOT / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
            n += 1
        print("✅ 已从备份恢复 %d 个文件" % n)
        return 0

    if args.file:
        targets = [Path(args.file)]
    else:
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
        print()
        print("跳过的文件 %d 个：" % len(failed))
        for name, err in failed[:10]:
            print("  %s: %s" % (name, err))


if __name__ == "__main__":
    main()
