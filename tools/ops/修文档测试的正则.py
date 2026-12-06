# -*- coding: utf-8 -*-
r"""修三个文档测试里的正则（上一轮被 shell 转义搞坏了）。

坏在哪：
    正则里的反引号被吃掉，变成 `r"([^]+?\.(?:md|..))"` —— 空字符集，re 直接报错。

修法：
    把正则改成不含裸反引号的写法：用 chr(96) 拼一个反引号常量再加进去，
    这样既避开 shell，也避开 Python 字符串里的引号转义。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
BT = chr(96)   # `
BS = chr(92)   # \

RE_DOCS = '([^' + BT + ']+?' + BS + '.(?:md|docx|png|gif))'
RE_ROWS = '^' + BS + '| ' + BT + '([^' + BT + ']+)' + BT


def patch(rel, old, new):
    p = R / rel
    t = p.read_text(encoding="utf-8")
    if old not in t:
        print("  ⚠️ 未匹配: %s" % rel)
        return False
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    print("  ✅ %s" % rel)
    return True


def main():
    bad_docs = 'paths = re.findall(r"([^' + BT + ']+?' + BS + '.(?:md|docx|png|gif))", text)'
    good_docs = 'paths = re.findall(r"' + RE_DOCS + '", text)'
    patch("tests/test_docs_index.py", bad_docs, good_docs)

    bad_rows = 'paths = re.findall(r"^' + BS + BS + '| ([^' + BT + ']+)", text, re.M)'
    good_rows = 'paths = re.findall(r"' + RE_ROWS + '", text, re.M)'
    patch("tests/test_file_guide.py", bad_rows, good_rows)
    patch("tests/test_script_guide.py", bad_rows, good_rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
