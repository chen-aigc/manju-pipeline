# -*- coding: utf-8 -*-
"""验证监控页是否加进去了"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

p = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(p, encoding='utf-8').read()

checks = [
    ('<button data-view="monitor">', '监控按钮'),
    ('<section id="view-monitor"', '监控 section'),
    ('function initMonitor()', 'initMonitor'),
    ('function pollMonitor()', 'pollMonitor'),
    ('function renderMonitor(', 'renderMonitor'),
    ('function startMonitor()', 'startMonitor'),
    ('function stopMonitor()', 'stopMonitor'),
    ("if (v === 'monitor')", 'show 分支'),
    ('id="btnMonitorToggle"', '开关按钮'),
    ('id="monitorInterval"', '间隔选择'),
    ('id="monitorJobs"', '任务容器'),
    ('fetch(\'/api/progress/all\')', 'progress/all 调用'),
]

for pat, label in checks:
    print('  %s %s' % ('OK  ' if pat in c else 'MISS', label))

print()
print('文件长度:', len(c))
