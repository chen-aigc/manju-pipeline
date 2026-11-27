# -*- coding: utf-8 -*-
"""第三遍：处理跨行的 % 格式化。

典型形态：
    msg = ("%s  %-10s %-8s %3s%%  %s"
           % (a, b, c, d, e))

    print(
        "%s: %s" % (name, value)
    )

难点：替换区间跨多行，不能按单行切片做。做法是：
    1. 定位起始行/列 和 结束行/列
    2. 拼成 prefix + 新f-string + suffix
    3. 把中间那些整行删掉

风险：如果表达式旁边有注释、或者中间行夹着别的东西，
      拼起来就会破坏语法。所以每处替换后都做 ast.parse 校验，
      整个文件不通过就全部回滚该文件（不写盘）。
"""
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju\src\manju")

# 复用第二遍的转换逻辑（支持宽度/精度）
import importlib.util
_spec = importlib.util.spec_from_file_location(
    "c2", r"D:\deepseek文件区\manju\tools\转fstring2.py")
c2 = importlib.util.module_from_spec(_spec)
sys_argv_backup = sys.argv
sys.argv = ["x"]
_spec.loader.exec_module(c2)
sys.argv = sys_argv_backup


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

    # 只收集跨行节点，按 (行, 列) 从后往前排，这样替换不会互相影响
    multi = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mod):
            continue
        left = node.left
        if not (isinstance(left, ast.Constant) and isinstance(left.value, str)):
            continue
        if node.lineno == node.end_lineno:
            continue   # 单行的第一遍已经处理过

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

        new_src = c2.convert_fmt(left.value, args)
        if new_src is None:
            continue

        try:
            ast.parse(new_src, mode="eval")
        except SyntaxError:
            continue

        # 检查中间那些行有没有注释（有注释就不能简单删掉）
        has_comment = False
        for ln in range(node.lineno, node.end_lineno + 1):
            text = lines[ln - 1]
            # 简单判断：不在字符串里的 #
            in_str = False
            q = ""
            for ch in text:
                if in_str:
                    if ch == q:
                        in_str = False
                elif ch in "'\"":
                    in_str = True
                    q = ch
                elif ch == "#":
                    has_comment = True
                    break
            if has_comment:
                break
        if has_comment:
            continue

        sl = node.lineno
        el = node.end_lineno
        sc = byte_to_char_col(lines[sl - 1], node.col_offset)
        ec = byte_to_char_col(lines[el - 1], node.end_col_offset)

        # 校验起点
        start_seg = lines[sl - 1][sc:sc + 1]
        if start_seg not in ("'", '"'):
            continue

        # 合并后如果太长就跳过。
        # 跨行格式串合并成单行 f-string 后往往超过 200 字符（隐式字符串
        # 连接的提示文本尤其明显），虽然语法没问题，但可读性反而变差，
        # 而且会让 git diff 看起来像整段重写。这种就留原样。
        prefix_len = sc
        suffix_len = len(lines[el - 1]) - ec
        if prefix_len + len(new_src) + suffix_len > 200:
            continue

        multi.append((sl, sc, el, ec, new_src))

    if not multi:
        return 0, ""

    # 从后往前替换（跨行替换会改变行号，倒序最安全）
    multi.sort(key=lambda x: (-x[0], -x[1]))

    # 检查是否有区间重叠（嵌套的跨行表达式）
    overlap = False
    for i in range(len(multi) - 1):
        a = multi[i]
        b = multi[i + 1]
        # 后面那个的结束位置是否超过前面那个的起点
        if (b[2], b[3]) > (a[0], a[1]):
            overlap = True
            break

    if overlap:
        # 有嵌套就全部放弃（宁可少转，不能转错）
        return 0, ""

    changed = 0
    for (sl, sc, el, ec, new_src) in multi:
        start_line = lines[sl - 1]
        end_line = lines[el - 1]
        prefix = start_line[:sc]
        suffix = end_line[ec:]
        merged = prefix + new_src + suffix
        lines[sl - 1:el] = [merged]
        changed += 1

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
