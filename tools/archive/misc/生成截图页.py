# -*- coding: utf-8 -*-
"""生成用于截图的临时 HTML：直接去掉 show('home') 的兜底，目标页默认显示。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

SRC = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
OUT_DIR = r'D:\deepseek文件区\manju\架构图\截图'

html = io.open(SRC, encoding='utf-8').read()


def make_page(target):
    """生成一个只显示 target 页的临时 HTML。"""
    t = html

    # 1. 所有 section：目标页去 hide，其他加 hide
    def repl(m):
        sid = m.group(1)
        if sid == target:
            return '<section id="view-%s">' % sid
        return '<section id="view-%s" class="hide">' % sid

    t = re.sub(r'<section id="view-(\w+)"(?: class="hide")?>', repl, t)

    # 2. 把 checkAuth 里的 show('home') 去掉（避免覆盖）
    t = t.replace("show('home')", "/* show home disabled for screenshot */")

    # 3. 应用启动时调用的初始 show 去掉
    t = re.sub(r"\bshow\('home'\);", "/* noop */", t)

    # 4. 确保目标页的 init 被调用：在最后的 </script> 前加
    init_fn = {
        'ext3d': 'initExt3D',
        'radio': 'initRadio',
    }.get(target)
    if init_fn:
        inject = (
            "\n\n/* 截图专用：直接初始化目标页 */\n"
            "document.addEventListener('DOMContentLoaded', function() {\n"
            "  setTimeout(function() {\n"
            "    try { %s(); } catch (e) { console.warn(e); }\n"
            "  }, 200);\n"
            "});\n" % init_fn
        )
        idx = t.rfind('</script>')
        t = t[:idx] + inject + t[idx:]

    path = OUT_DIR + '\\_test_%s.html' % target
    io.open(path, 'w', encoding='utf-8').write(t)
    print("  已生成:", path)
    return path


print("生成截图专用页面:")
make_page('ext3d')
make_page('radio')
print()
print("注意：这些页面通过 http 打开（不是 file://），才能访问 API")
