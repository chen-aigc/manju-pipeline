# -*- coding: utf-8 -*-
"""给三个 HTML 加打印专用 CSS，解决：
1. 横向被裁切
2. 内容溢出到第 2 页
3. 打印边距过大
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

DIR = r'D:\deepseek文件区\manju\架构图'

PRINT_CSS = r'''
  /* ========== 打印 / PDF 导出专用 ========== */
  @media print {
    @page {
      size: A4 landscape;
      margin: 8mm;
    }
    body {
      width: auto !important;
      padding: 0 !important;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }
    .title { font-size: 24px !important; margin-bottom: 4px !important; }
    .subtitle { font-size: 11px !important; margin-bottom: 14px !important; }
    .layer { margin-bottom: 8px !important; padding: 8px 12px 10px !important; }
    .layer-label { font-size: 12px !important; margin-bottom: 7px !important; }
    .box { padding: 6px 8px !important; }
    .box .n { font-size: 11px !important; }
    .box .d { font-size: 9px !important; margin-top: 2px !important; }
    .group { padding: 6px !important; }
    .group .gt { font-size: 10px !important; margin-bottom: 4px !important;
                 padding-bottom: 3px !important; }
    .group .item { padding: 3px 5px !important; margin-bottom: 3px !important; }
    .group .item b { font-size: 9.5px !important; }
    .group .item span { font-size: 8.5px !important; }
    .plugins .box { padding: 6px !important; }
    .plugins .box .m { font-size: 9px !important; line-height: 1.45 !important; }
    .down { font-size: 11px !important; margin: 2px 0 4px !important; }
    .row, .chain, .groups, .plugins, .exts { gap: 6px !important; }
    /* 禁止元素跨页断开 */
    .layer, .box, .group { break-inside: avoid; }
  }
'''

# 处理三个文件
files = [
    '01_总体架构.html',
    '02_流水线数据流.html',
    '03_安全与可回溯.html',
]

for fn in files:
    p = os.path.join(DIR, fn)
    if not os.path.exists(p):
        print("  -  %s 不存在" % fn)
        continue

    t = io.open(p, encoding='utf-8').read()

    if '打印 / PDF 导出专用' in t:
        print("  -  %s 已有打印样式" % fn)
        continue

    # 在 </style> 前插入
    idx = t.rfind('</style>')
    if idx < 0:
        print("  ❌ %s 找不到 </style>" % fn)
        continue

    t = t[:idx] + PRINT_CSS + t[idx:]
    io.open(p, 'w', encoding='utf-8').write(t)
    print("  ✅ %s 已加打印样式" % fn)

print()
print("完成。")
