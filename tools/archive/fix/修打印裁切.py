# -*- coding: utf-8 -*-
"""修复打印裁切：用 transform scale 强制缩到纸宽。

根本问题：
    A4 横向可打印宽度 ≈ 1047px（277mm @96dpi）
    而 body 宽度设的 1720px，超出纸宽 64%

解决：
    打印时用 transform: scale() 把整个内容等比缩到纸宽内。
    scale = 1047 / 1720 ≈ 0.6

注意：
    transform scale 不受普通的 width 限制影响，
    必须作用在包装元素上，并用 transform-origin: top left。
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

DIR = r'D:\deepseek文件区\manju\架构图'

# 新打印样式：用 zoom 属性（比 transform 更可靠，会重排布局）
PRINT_CSS = r'''
  /* ========== 打印 / PDF 导出：强制缩放到 A4 横向纸宽 ========== */
  @media print {
    @page {
      size: A4 landscape;
      margin: 6mm;
    }
    html {
      /* 关键：整个文档缩放到 68%，1720px * 0.68 ≈ 1170px */
      /* 稍大于 A4 横向可打印宽度，留白给浏览器边距 */
      zoom: 68%;
    }
    body {
      width: 1720px !important;
      padding: 8px !important;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }
    /* 稍微收紧内部间距 */
    .layer { margin-bottom: 10px !important; }
    .down { margin: 3px 0 6px !important; }
    /* 禁止元素跨页 */
    .layer, .box, .group, .stage { break-inside: avoid; }
  }
'''


def fix_html(fn, extra_css=''):
    p = os.path.join(DIR, fn)
    if not os.path.exists(p):
        print("  -  %s 不存在" % fn)
        return

    t = io.open(p, encoding='utf-8').read()

    # 删掉旧的打印样式块
    # 匹配 /* ========== 打印 ... */ 到最后一个 } 之前
    for marker in ('打印 / PDF 导出专用', '打印 / PDF 导出：强制缩放'):
        idx = t.find(marker)
        if idx < 0:
            continue
        # 找到这整个 media print 块
        start = t.rfind('@media print', 0, idx + 50)
        if start < 0:
            start = idx
        # 从 start 找匹配的大括号
        depth = 0
        i = t.find('{', start)
        if i < 0:
            continue
        j = i
        while j < len(t):
            if t[j] == '{':
                depth += 1
            elif t[j] == '}':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        t = t[:start] + t[j + 1:]

    # 插入新打印样式
    idx = t.rfind('</style>')
    if idx < 0:
        print("  ❌ %s 找不到 </style>" % fn)
        return

    t = t[:idx] + PRINT_CSS + extra_css + t[idx:]
    io.open(p, 'w', encoding='utf-8').write(t)
    print("  ✅ %s" % fn)


# 图 2、3 有额外的 CSS 类，需要额外收紧
EXTRA_PIPE = r'''
  @media print {
    .stages { gap: 8px !important; }
    .stage .hd { padding: 6px !important; }
    .stage .hd .t { font-size: 11px !important; }
    .stage .hd .s { font-size: 8px !important; }
    .stage .bd { padding: 6px !important; }
    .stage .bd .it { padding: 4px 5px !important; margin-bottom: 4px !important;
                     font-size: 9px !important; }
    .artifacts { gap: 8px !important; }
    .art { padding: 8px !important; }
    .art .nm { font-size: 10px !important; }
    .art .lb { font-size: 8.5px !important; }
    .notes { padding: 10px 14px !important; }
    .notes .t { font-size: 12px !important; margin-bottom: 8px !important; }
    .notes .nrow { font-size: 9.5px !important; margin-bottom: 5px !important; }
    .notes .nk { flex: 0 0 85px !important; }
  }
'''

EXTRA_SEC = r'''
  @media print {
    .gates .box .d { font-size: 8.5px !important; line-height: 1.35 !important; }
    .gates .arrow { flex: 0 0 22px !important; font-size: 14px !important; }
    .bugbox { padding: 10px 14px !important; }
    .bugbox .t { font-size: 11.5px !important; margin-bottom: 6px !important; }
    .bugbox .l { font-size: 9.5px !important; line-height: 1.55 !important; }
    .two { gap: 10px !important; }
    .steps .st { padding: 5px 0 !important; gap: 7px !important; }
    .steps .num { flex: 0 0 18px !important; height: 18px !important;
                  font-size: 9px !important; }
    .steps .tx .h { font-size: 10.5px !important; }
    .steps .tx .b { font-size: 9px !important; }
    .checks .ck { padding: 4px 0 !important; font-size: 9.5px !important; }
    .checks .ck .k { flex: 0 0 88px !important; }
    .policies { gap: 8px !important; }
    .policy .hd { padding: 6px !important; font-size: 11px !important; }
    .policy .bd { padding: 7px !important; font-size: 9px !important; }
    .policy .rk { font-size: 9px !important; margin-top: 4px !important; }
    .versions { gap: 10px !important; }
    .versions .box .d { font-size: 8.5px !important; }
  }
'''

if __name__ == '__main__':
    print("修复打印裁切...")
    print()
    fix_html('01_总体架构.html')
    fix_html('02_流水线数据流.html', EXTRA_PIPE)
    fix_html('03_安全与可回溯.html', EXTRA_SEC)
    print()

    # 验证：检查 zoom 是否加上了
    print("验证:")
    for fn in ('01_总体架构.html', '02_流水线数据流.html', '03_安全与可回溯.html'):
        p = os.path.join(DIR, fn)
        t = io.open(p, encoding='utf-8').read()
        has_zoom = 'zoom: 68%' in t
        has_media = '@media print' in t
        print("  %-28s zoom=%s  media_print=%s"
              % (fn, "✅" if has_zoom else "❌", "✅" if has_media else "❌"))
