# -*- coding: utf-8 -*-
"""把 index.html 的内联 <style> 拆成独立 CSS 文件。

关键：按「完整规则块」切，不是按行切。

    上一版按行切，一条跨多行的规则会被切成两半：
        header { display: flex; ...
        padding: 14px 0 14px;        ← 这行被扔到另一个文件里去了
    结果 CSS 直接坏掉。

    这里用括号配对解析出每一个完整规则（含跨行的），
    再按选择器归类，保证规则不被切断。
"""
import re
import sys
from pathlib import Path


def parse_rules(css):
    """把 CSS 切成完整规则块。

    Returns:
        [{"selector": "...", "body": "...", "raw": "完整原文", "kind": "rule|media|comment"}]
    """
    rules = []
    i = 0
    n = len(css)

    while i < n:
        # 跳空白
        while i < n and css[i] in " \t\r\n":
            i += 1
        if i >= n:
            break

        # 注释
        if css.startswith("/*", i):
            end = css.find("*/", i + 2)
            end = n if end < 0 else end + 2
            rules.append({"selector": "", "body": "",
                          "raw": css[i:end], "kind": "comment"})
            i = end
            continue

        # 找本规则的 { （先看有没有 ; 结尾的 @import 之类）
        j = i
        depth = 0
        brace = -1
        while j < n:
            c = css[j]
            if c == "{":
                brace = j
                break
            if c == ";":
                # 无块的声明（@charset / @import）
                rules.append({"selector": css[i:j].strip(),
                              "body": "", "raw": css[i:j + 1].strip(),
                              "kind": "decl"})
                i = j + 1
                break
            j += 1
        if brace < 0:
            if j < n and css[j] == ";":
                continue
            break

        selector = css[i:brace].strip()

        # 配对括号找块尾
        depth = 0
        k = brace
        while k < n:
            if css[k] == "{":
                depth += 1
            elif css[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        body = css[brace + 1:k]
        raw = css[i:k + 1].strip()

        kind = "media" if selector.startswith("@media") else "rule"
        rules.append({"selector": selector, "body": body,
                      "raw": raw, "kind": kind})
        i = k + 1

    return rules


# 基础层：重置、变量、主题、body 这类必须最先加载的
_BASE_SEL = re.compile(
    r"^\s*(\*|:root|html|body|\[data-theme)"
    r"|^\s*(input|select|textarea|button|a|label)\s*[,\{]"
    r"|^\s*::?selection"
    r"|^\s*img\b")

# 布局层
_LAYOUT_SEL = re.compile(
    r"^\s*(header|nav|\.wrap|\.panel|\.hero|\.stat-row|\.row|\.grid"
    r"|\.scroll-box|main|section|h1|h2|footer|\.to-top)\b")


def classify(rule):
    """判断规则属于哪个文件。

    顺序很重要：先判基础层（:root / * / body），
    否则 :root 会被归到 components，导致变量在使用它的文件之后才定义。
    """
    if rule["kind"] == "media":
        return "responsive"
    if rule["kind"] == "decl":
        return "base"
    if rule["kind"] == "comment":
        return "base"
    sel = rule["selector"]
    if _BASE_SEL.match(sel):
        return "base"
    if _LAYOUT_SEL.match(sel):
        return "layout"
    return "components"


def main(html_path, out_dir):
    html_path = Path(html_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    t = html_path.read_text(encoding="utf-8")
    m = re.search(r"<style[^>]*>(.*?)</style>", t, re.S)
    if not m:
        print("没有 <style>")
        return 1
    css = m.group(1)

    rules = parse_rules(css)
    print("解析出 %d 个规则块" % len(rules))

    buckets = {"base": [], "layout": [], "components": [], "responsive": []}
    for r in rules:
        buckets[classify(r)].append(r)

    headers = {
        "base": "/* 变量 / 重置 / 深色主题 / body —— 从 index.html 内联 style 抽出 */",
        "layout": "/* 布局：header / nav / wrap / panel / row / grid */",
        "components": "/* 组件：按钮 / 表单 / 表格 / toast / 各类业务块 */",
        "responsive": "/* 响应式断点（必须最后加载，覆盖前面的规则） */",
    }

    for name, rs in buckets.items():
        parts = [headers[name], ""]
        for r in rs:
            parts.append(r["raw"])
            parts.append("")
        p = out_dir / ("%s.css" % name)
        p.write_text("\n".join(parts), encoding="utf-8")
        print("  %-16s %2d 块  %6.1f KB"
              % (p.name, len(rs), p.stat().st_size / 1024))

    # 用 <link> 替换内联 style
    links = "\n".join(
        '<link rel="stylesheet" href="/static/css/%s.css">' % n
        for n in ("base", "layout", "components", "responsive"))
    new_t = t[:m.start()] + links + t[m.end():]
    html_path.write_text(new_t, encoding="utf-8")
    print("\n已把内联 style 换成 4 个 <link>")
    print("index.html: %.1f KB" % (len(new_t) / 1024))
    return 0


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "index.html"
    d = sys.argv[2] if len(sys.argv) > 2 else "css"
    sys.exit(main(a, d))
