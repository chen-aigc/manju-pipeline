/**
 * 日志页：一个项目跨集的事件流水。
 *
 * 和「成片页里的本集事件」的区别：
 *   那边只看一集、跟着成片走；这里是跨集汇总，
 *   用来回答「这几天到底跑了什么、哪一步在反复失败」。
 */
import { Logs, Projects } from '../api.js';
import { el, mount, table, fmtTime, toast } from '../utils.js';

const STORE_KEY = 'manju_logs_target';

// 渲染 日志页：一个项目跨集的事件流水
export async function render(view) {
  const state = {
    projects: [],
    name: '',
    events: [],
    onlyBad: true,
    stage: '',
  };

  const bar = el('div', { class: 'panel' });
  const summary = el('div', { class: 'panel' });
  const list = el('div', { class: 'panel' });
  mount(view, [bar, summary, list]);

  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
    if (saved.name) state.name = saved.name;
  } catch (e) { /* 忽略 */ }

  try {
    const d = await Projects.list();
    const arr = Array.isArray(d) ? d : (d.projects || []);
    state.projects = arr.map((p) => (typeof p === 'string' ? p : p.name))
      .filter(Boolean);
  } catch (e) {
    state.projects = [];
  }
  if (!state.name && state.projects.length) state.name = state.projects[0];

  renderBar();
  await load();

  /* ---------------- 顶栏 ---------------- */

  function renderBar() {
    if (!state.projects.length) {
      mount(bar, [el('p', { class: 'muted' }, '还没有项目')]);
      return;
    }

    const sel = el('select', {
      style: { width: '220px' },
      onchange: async (e) => {
        state.name = e.target.value;
        save();
        await load();
      },
    }, state.projects.map((n) => {
      const o = el('option', { value: n }, n);
      if (n === state.name) o.selected = true;
      return o;
    }));

    mount(bar, [
      el('div', {
        style: { display: 'flex', alignItems: 'flex-end', gap: '12px',
                 flexWrap: 'wrap' },
      }, [
        el('div', {}, [el('label', {}, '项目'), sel]),
        el('button', { class: 'ghost', onclick: () => load() }, '刷新'),
      ]),
    ]);
  }

  function save() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({ name: state.name }));
    } catch (e) { /* 忽略 */ }
  }

  /* ---------------- 数据 ---------------- */

  async function load() {
    if (!state.name) return;
    try {
      const d = await Logs.project(state.name, 2000);
      state.events = (d && d.events) || [];
    } catch (e) {
      state.events = [];
      toast('读取日志失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderSummary();
    renderList();
  }

  /* ---------------- 概览 ---------------- */

  function renderSummary() {
    const all = state.events;
    const bad = all.filter(isBad);
    const stages = {};
    all.forEach((e) => {
      stages[e.stage] = (stages[e.stage] || 0) + 1;
    });

    mount(summary, [
      el('h2', {}, '概览 · ' + state.name),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))',
                 gap: '14px' },
      }, [
        kv('事件总数', String(all.length)),
        kv('异常', String(bad.length), bad.length ? 'var(--warn)' : 'inherit'),
        kv('阶段', String(Object.keys(stages).length)),
        kv('最近一条', all.length ? fmtTime(all[all.length - 1].ts) : '—'),
      ]),
      el('p', { class: 'muted', style: { marginTop: '10px',
                                        fontSize: '12px' } },
        Object.entries(stages).map(([k, v]) => stageText(k) + ' ' + v)
          .join(' ｜ ') || '—'),
    ]);
  }

  /* ---------------- 列表 ---------------- */

  function renderList() {
    const stages = Array.from(new Set(state.events.map((e) => e.stage)))
      .filter(Boolean);

    const stageSel = el('select', {
      style: { width: '140px' },
      onchange: (e) => { state.stage = e.target.value; renderList(); },
    }, [el('option', { value: '' }, '全部阶段')].concat(
      stages.map((s) => {
        const o = el('option', { value: s }, stageText(s));
        if (s === state.stage) o.selected = true;
        return o;
      })));

    const btn = (label, on, fn) => el('button', {
      class: 'ghost' + (on ? ' on' : ''),
      onclick: fn,
    }, label);

    let rows = state.events;
    if (state.onlyBad) rows = rows.filter(isBad);
    if (state.stage) rows = rows.filter((e) => e.stage === state.stage);
    rows = rows.slice(-300).reverse();

    const tbl = table([
      { key: 'ts', label: '时间', fmt: (v) => fmtTime(v) },
      { key: 'chapter', label: '集', fmt: (v) => (v ? '第' + v + '集' : '—') },
      { key: 'stage', label: '阶段', fmt: (v) => stageText(v) },
      { key: 'shot', label: '镜',
        fmt: (v) => (v === null || v === undefined) ? '—' : '#' + v },
      { key: 'provider', label: '供应商' },
      { key: 'status', label: '状态', fmt: (v) => statusText(v) },
      { key: 'elapsed', label: '耗时',
        fmt: (v) => v ? Number(v).toFixed(1) + 's' : '—' },
      { key: 'detail', label: '说明' },
    ], rows.map((e) => Object.assign({}, e, { _bad: isBad(e) })), '没有日志');

    // 异常行标色
    tbl.querySelectorAll('tbody tr').forEach((tr, i) => {
      const rec = rows[i];
      if (rec && rec._bad) {
        tr.style.color = 'var(--warn)';
      }
    });

    mount(list, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 marginBottom: '12px', flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '事件'),
        el('span', { class: 'muted' }, '显示 ' + rows.length + ' 条'),
        el('div', { style: { display: 'flex', gap: '6px' } }, [
          btn('仅异常', state.onlyBad, () => {
            state.onlyBad = true; renderList();
          }),
          btn('全部', !state.onlyBad, () => {
            state.onlyBad = false; renderList();
          }),
        ]),
        el('div', { style: { marginLeft: 'auto' } }, [stageSel]),
      ]),
      tbl,
    ]);
  }
}

function isBad(e) {
  return e && (e.status === 'failed' || e.status === 'degraded');
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '16px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}

function stageText(k) {
  const m = {
    script: '剧本', image: '出图', video: '视频', tts: '配音',
    bgm: '配乐', edit: '剪辑', report: '报告', audio: '音频',
    radio: '电台', scene3d: '3D场景', consistency: '一致性',
  };
  return m[k] || String(k || '—');
}

function statusText(s) {
  const m = {
    ok: '正常', done: '完成', failed: '失败', degraded: '降级',
    skipped: '跳过', stale: '中断', running: '运行中',
  };
  return m[s] || String(s || '—');
}
