# -*- coding: utf-8 -*-
"""设置页「输出规格」加「电影调色」下拉。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views\settings.js")
t = P.read_text(encoding="utf-8")

OLD = """    mount(outputBox, [
      row('成片输出', '抽卡尺寸', '出图时用多大画', genSel),
      row(null, '输出分辨率', '成片最后输出的尺寸', resSel),
      el('div', { style: { marginTop: '12px' } }, [
        el('button', { class: 'ghost', onclick: saveSettings }, '保存输出设置'),
      ]),
    ]);"""

NEW = """    // 调色强度：0 表示跳过整段调色，成片阶段能省 100 秒左右
    const gradeSel = el('select', {
      style: { width: '100%' },
      onchange: (e) => { state.values.GRADE_STRENGTH = e.target.value; },
    }, [
      opt('0', '不调色（最快，成片阶段省约 100 秒）',
          state.values.GRADE_STRENGTH),
      opt('0.5', '轻度', state.values.GRADE_STRENGTH),
      opt('1', '标准（推荐）', state.values.GRADE_STRENGTH),
      opt('1.5', '强烈', state.values.GRADE_STRENGTH),
    ]);

    mount(outputBox, [
      row('成片输出', '抽卡尺寸', '出图时用多大画', genSel),
      row(null, '输出分辨率', '成片最后输出的尺寸', resSel),
      row(null, '电影调色', 'S 曲线 + 冷暖分离 + 暗角 + 锐化 + 颗粒。'
        + '不调色的话成片阶段能快 100 秒左右。', gradeSel),
      el('div', { style: { marginTop: '12px' } }, [
        el('button', { class: 'ghost', onclick: saveSettings }, '保存输出设置'),
      ]),
    ]);"""

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ 设置页加调色下拉")
else:
    print("  ❌ 没匹配到")

# 保存时把 GRADE_STRENGTH 一起提交（看保存逻辑用的是哪个列表）
import re
m = re.search(r"'IMAGE_GEN_SIZE',\s*'OUTPUT_RESOLUTION',", t)
if m:
    print("  ℹ️ 保存字段列表在: %r" % m.group(0))
