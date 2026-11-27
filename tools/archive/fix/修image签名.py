# -*- coding: utf-8 -*-
"""给所有 image 插件的 generate() 加 **kwargs 兜底。"""

import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

D = r'D:\deepseek文件区\manju\src\manju\plugins\image'

OLD_SIGS = [
    "def generate(self, prompt, negative, seed, size, ref_image=None):",
    "def generate(self, prompt, negative, size, ref_image=None):",
]

NEW_SIG = ("def generate(self, prompt, negative, seed, size, ref_image=None,"
           " **kwargs):")

changed = []
for fn in sorted(os.listdir(D)):
    if not fn.endswith(".py") or fn == "__init__.py":
        continue
    p = os.path.join(D, fn)
    t = io.open(p, encoding='utf-8').read()
    orig = t

    for old in OLD_SIGS:
        if old in t:
            t = t.replace(old, NEW_SIG)
            changed.append(fn)
            break

    if t != orig:
        io.open(p, 'w', encoding='utf-8').write(t)

print("已修改:")
for c in changed:
    print("  -", c)
if not changed:
    print("  （无变化）")
