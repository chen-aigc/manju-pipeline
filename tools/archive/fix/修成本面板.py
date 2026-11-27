# -*- coding: utf-8 -*-
"""重写任务页的「成本」面板。

原来的写法：
    const rows = Object.entries(cost).map(([k, v]) => ({ k, v: String(v) }));

    把 cost 对象里所有字段都当表格行。但 cost 的字段是给程序看的：
        known_si / unknown_min_si / total_max_yuan ...
    用户看到的是「known_si 0」「[object Object]」这种东西 —— 完全看不懂。

正确做法：
    cost 的语义是「这一集花了多少钱」加上「有哪些分项」，应该显示成：
        ¥0.00                    ← 大字总额
        另有 N 项未计价（¥x~¥y）  ← 只在真有未知项时才提示
        按阶段：出图 / 视频 / 配音 …  各多少钱
        按引擎：doubao / jimeng …    各多少钱

    空跑或纯本地操作时总额是 0，显示「这一集没有花钱」比「¥0.0000」直白。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views\job.js")
t = P.read_text(encoding="utf-8")

OLD = '''  function renderCost() {
    const j = state.current;
    if (!j) { mount(costPanel, []); return; }

    const cost = j.cost || {};
    const yuan = cost.yuan !== undefined ? cost.yuan : null;
    const rows = Object.entries(cost).filter(([k]) => k !== 'yuan')
      .map(([k, v]) => ({ k: stageText(k), v: String(v) }));

    const children = [el('h2', {}, '成本')];
    if (yuan !== null) {
      children.push(el('p', {
        style: { fontSize: '22px', fontWeight: '600', color: 'var(--accent)' },
      }, '¥' + Number(yuan).toFixed(4)));
    } else {
      children.push(el('p', { class: 'muted' }, '暂无成本记录'));
    }
    if (rows.length) {
      children.push(table([
        { key: 'k', label: '阶段' },
        { key: 'v', label: '金额（元）' },
      ], rows));
    }
    mount(costPanel, children);
  }'''

NEW = '''  function renderCost() {
    const j = state.current;
    if (!j) { mount(costPanel, []); return; }

    // cost 的字段是给程序看的（known_si / total_max_yuan …），
    // 不能直接罗列给用户。这里按语义取几个数，再翻译成人话。
    const c = j.cost || {};
    const num = (v) => Number(v || 0);
    const known = num(c.known_yuan);
    const totalMax = num(c.total_max_yuan);
    const totalMin = num(c.total_min_yuan);
    const unknownN = num(c.unknown_count);

    const children = [el('h2', {}, '成本')];

    // 总额：确认花钱就用大字，没花钱就说清楚为什么是 0
    if (known > 0) {
      children.push(el('p', {
        style: {
          fontSize: '26px', fontWeight: '600',
          color: 'var(--accent)', margin: '2px 0 6px',
        },
      }, '¥' + known.toFixed(2)));
    } else {
      children.push(el('p', { class: 'muted' },
        '这一集没有花钱（本地操作或空跑测试）'));
    }

    // 只有真存在「算不出准确价格」的项时才提示区间
    if (unknownN > 0) {
      children.push(el('p', {
        class: 'muted', style: { fontSize: '13px', margin: '2px 0 6px' },
      }, '另有 ' + unknownN + ' 项没拿到准确价格，估算在 ¥'
        + totalMin.toFixed(2) + ' ~ ¥' + totalMax.toFixed(2) + ' 之间'));
    }

    // 按阶段：只列真的花了钱的阶段，全 0 就不显示（空跑时省得一屏 0）
    const stageRows = Object.entries(c.by_stage || {})
      .map(([k, v]) => ({ stage: stageText(k), yuan: num(v) }))
      .filter((r) => r.yuan > 0)
      .sort((a, b) => b.yuan - a.yuan);
    if (stageRows.length) {
      children.push(el('h3', {
        style: { fontSize: '14px', margin: '12px 0 6px' },
      }, '按阶段'));
      children.push(table([
        { key: 'stage', label: '阶段' },
        { key: 'yuan', label: '金额', fmt: (v) => '¥' + num(v).toFixed(2) },
      ], stageRows));
    }

    // 按引擎
    const provRows = Object.entries(c.by_provider || {})
      .map(([k, v]) => ({ provider: k, yuan: num(v) }))
      .filter((r) => r.yuan > 0)
      .sort((a, b) => b.yuan - a.yuan);
    if (provRows.length) {
      children.push(el('h3', {
        style: { fontSize: '14px', margin: '12px 0 6px' },
      }, '按引擎'));
      children.push(table([
        { key: 'provider', label: '引擎' },
        { key: 'yuan', label: '金额', fmt: (v) => '¥' + num(v).toFixed(2) },
      ], provRows));
    }

    mount(costPanel, children);
  }'''

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    P.write_text(t, encoding="utf-8")
    print("  ✅ 重写 renderCost")
else:
    print("  ❌ 没匹配到（可能已经改过）")
