# -*- coding: utf-8 -*-
"""修剩余的变量遮蔽（ESLint no-shadow）。

三处：
    utils.js:27      toast 里 const el 遮蔽了 el() 函数
    chapter.js:798   attachWheelScroll(el) 参数遮蔽了 el() 函数
    memory.js:244    已修（d → det）
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js")
n = 0


# ---------- 1. utils.js ----------
p = ROOT / "utils.js"
t = p.read_text(encoding="utf-8")
old = """export function toast(msg, ms) {
  const el = $('#toast');
  if (!el) return;
  el.textContent = String(msg);
  el.classList.add('show');"""
new = """export function toast(msg, ms) {
  // 变量不能叫 el —— 会遮蔽本模块导出的 el() 元素创建函数
  const box = $('#toast');
  if (!box) return;
  box.textContent = String(msg);
  box.classList.add('show');"""
if old in t:
    t = t.replace(old, new, 1)
    # 该函数里后续的 el 也要改
    # 找到 toast 函数体结尾
    i = t.find("export function toast")
    j = t.find("\n}\n", i)
    body = t[i:j]
    body2 = re.sub(r"(?<![A-Za-z0-9_.])el(?=[.\[)])", "box", body)
    body2 = body2.replace("const box = $('#toast')", "const box = $('#toast')")
    t = t[:i] + body2 + t[j:]
    p.write_text(t, encoding="utf-8")
    n += 1
    print("  ✅ utils.js: toast 里的 el → box")
else:
    print("  ⚠️ utils.js 没匹配到")

# ---------- 2. chapter.js 的 attachWheelScroll ----------
p = ROOT / "views" / "chapter.js"
t = p.read_text(encoding="utf-8")
start = t.find("function attachWheelScroll(el, axis) {")
if start < 0:
    print("  ⚠️ chapter.js 没找到 attachWheelScroll")
else:
    # 找函数结束（顶层右花括号）
    i = start
    depth = 0
    end = -1
    for k in range(start, len(t)):
        if t[k] == "{":
            depth += 1
        elif t[k] == "}":
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    func = t[start:end]
    # 参数改名
    func2 = func.replace("function attachWheelScroll(el, axis) {",
                         "function attachWheelScroll(node, axis) {", 1)
    # 函数体内所有独立出现的 el 改成 node
    head, sep, body = func2.partition("\n")
    body = re.sub(r"(?<![A-Za-z0-9_.$])el(?=[.\[])",
                  "node", body)
    func2 = head + sep + body
    t = t[:start] + func2 + t[end:]
    p.write_text(t, encoding="utf-8")
    n += 1
    print("  ✅ chapter.js: attachWheelScroll 的 el → node")

print()
print("  共改 %d 处" % n)
