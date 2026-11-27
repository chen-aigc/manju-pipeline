# -*- coding: utf-8 -*-
"""验证 GPU/成本面板已加入"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

p = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(p, encoding='utf-8').read()

checks = [
    ('id="gpuBody"', 'GPU 容器'),
    ('id="spendBody"', '成本容器'),
    ('id="monitorAlerts"', '告警条'),
    ('function refreshGpu()', 'refreshGpu'),
    ('function refreshSpend()', 'refreshSpend'),
    ('function refreshAlerts()', 'refreshAlerts'),
    ("fetch('/api/gpu')", 'gpu API'),
    ("fetch('/api/spend?days=7')", 'spend API'),
    ("fetch('/api/alerts')", 'alerts API'),
]

for pat, label in checks:
    print('  %s %s' % ('OK  ' if pat in c else 'MISS', label))

print()
print('文件长度:', len(c))
