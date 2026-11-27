# -*- coding: utf-8 -*-
"""修成片页（chapter.js）的成本面板 —— 和 job.js 一样的毛病。

问题：
    const items = Object.entries(d.cost);
    items.map(([k, v]) => kv(stageText(k), '¥' + Number(v || 0).toFixed(4)))

    把 cost 对象里所有字段都当金额显示。但 cost 的字段是给程序看的：
        known_si        → 显示成 ¥0.0000（用户看不懂 known_si 是什么）
        unknown_count   → 这是个「数量」，标成 ¥ 是错的
        by_stage        → 是个对象，Number({}) = NaN → 显示 ¥NaN

修法：
    和 job.js 统一：大字总额 + 只有真花钱时才列按阶段/按引擎。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views\chapter.js")
t = P.read_text(encoding="utf-8")

OLD = '''  function renderCost() {
    const d = state.data;
    if (!d) { mount(costBox, []); return; }

    const cost = d.cost || {};
    const items = Object.entries(cost);

    const children = [el('h2', {}, '成本明细')];
    if (!items.length) {
      children.push(el('p', { class: 'muted' }, '没有成本记录'));
    } else {
      children.push(el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))',
                 gap: '12px' },
      }, items.map(([k, v]) => kv(stageText(k), '¥' + Number(v || 0).toFixed(4)))));
    }
    mount(costBox, children);
  }'''

NEW = '''  function renderCost() {
    const d = state.data;
    if (!d) { mount(costBox, []); return; }

    // cost 的字段是给程序看的（known_si / by_stage …），不能直接罗列。
    // 原来那一版会把 by_stage 这种对象算成 Number({}) = NaN，显示「¥NaN」，
    // 还会把 unknown_count（数量）标成金额。
    const c = d.cost || {};
    const num = (v) => Number(v || 0);
    const known = num(c.known_yuan);
    const totalMax = num(c.total_max_yuan);
    const totalMin = num(c.total_min_yuan);
    const unknownN = num(c.unknown_count);

    const children = [el('h2', {}, '成本明细')];

    if (known > 0) {
      children.push(el('p', {
        style: {
          fontSize: '26px', fontWeight: '600',
          color: 'var(--accent)', margin: '2px 0 6px',
        },
      }, '¥' + known.toFixed(2)));
    } else if (unknownN > 0) {
      children.push(el('p', { class: 'muted' },
        '这一集有 ' + unknownN + ' 项拿不到准确价格'));
    } else {
      children.push(el('p', { class: 'muted' },
        '这一集没有花钱（本地处理或空跑测试）'));
    }

    if (unknownN > 0 && totalMax > 0) {
      children.push(el('p', {
        class: 'muted', style: { fontSize: '13px', margin: '0 0 6px' },
      }, '估算区间 ¥' + totalMin.toFixed(2) + ' ~ ¥' + totalMax.toFixed(2)));
    }

    // 按阶段（只列真花钱的）
    const stageRows = Object.entries(c.by_stage || {})
      .map(([k, v]) => ({ k: stageText(k), v: num(v) }))
      .filter((r) => r.v > 0)
      .sort((a, b) => b.v - a.v);
    if (stageRows.length) {
      children.push(el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))',
                 gap: '12px', marginTop: '6px' },
      }, stageRows.map((r) => kv(r.k, '¥' + r.v.toFixed(2)))));
    }

    // 按引擎（只列真花钱的）
    const provRows = Object.entries(c.by_provider || {})
      .map(([k, v]) => ({ k, v: num(v) }))
      .filter((r) => r.v > 0)
      .sort((a, b) => b.v - a.v);
    if (provRows.length) {
      children.push(el('h3', {
        style: { fontSize: '14px', margin: '12px 0 6px' },
      }, '按引擎'));
      children.push(el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))',
                 gap: '12px' },
      }, provRows.map((r) => kv(r.k, '¥' + r.v.toFixed(2)))));
    }

    mount(costBox, children);
  }'''

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ chapter.js 成本面板已重写")
else:
    print("  ❌ 没匹配到（可能已经改过）")
