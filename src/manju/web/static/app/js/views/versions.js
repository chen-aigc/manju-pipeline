/**
 * 版本页：剧本改过多少版、每一版是谁在什么时候改的。
 *
 * 和快照页的区别：
 *   快照 = 整个工作目录的存档（重）
 *   版本 = 单独一份剧本的历史（轻，每次改剧本自动存）
 *
 * 这里有三个层次：
 *   script_versions  剧本版本数
 *   snapshot_list    快照
 *   shot_variants    单个镜头的多版本（重做某一镜留下的）
 */
import { Versions, Projects } from '../api.js';
import { el, mount, table, fmtTime, fmtBytes, toast } from '../utils.js';

const STORE_KEY = 'manju_ver_target';

// 渲染 版本页：剧本改过多少版、每一版是谁在什么时候改的
export async function render(view) {
  const state = { projects: [], name: '', chapter: 1, data: null };

  const bar = el('div', { class: 'panel' });
  const head = el('div', { class: 'panel' });
  const latestBox = el('div', { class: 'panel' });
  const snapBox = el('div', { class: 'panel' });
  const varBox = el('div', { class: 'panel' });
  mount(view, [bar, head, latestBox, snapBox, varBox]);

  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
    if (saved.name) {
      state.name = saved.name;
      state.chapter = saved.chapter || 1;
    }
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

  function renderBar() {
    if (!state.projects.length) {
      mount(bar, [el('p', { class: 'muted' }, '还没有项目')]);
      return;
    }
    const projSel = el('select', {
      style: { width: '220px' },
      onchange: async (e) => {
        state.name = e.target.value;
        state.chapter = 1;
        save();
        await load();
      },
    }, state.projects.map((n) => {
      const o = el('option', { value: n }, n);
      if (n === state.name) o.selected = true;
      return o;
    }));

    const chapSel = el('select', {
      style: { width: '120px' },
      onchange: async (e) => {
        state.chapter = Number(e.target.value);
        save();
        await load();
      },
    }, [1, 2, 3, 4, 5].map((n) => {
      const o = el('option', { value: String(n) }, '第 ' + n + ' 集');
      if (n === state.chapter) o.selected = true;
      return o;
    }));

    mount(bar, [
      el('div', {
        style: { display: 'flex', alignItems: 'flex-end', gap: '12px',
                 flexWrap: 'wrap' },
      }, [
        el('div', {}, [el('label', {}, '项目'), projSel]),
        el('div', {}, [el('label', {}, '集'), chapSel]),
        el('button', { class: 'ghost', onclick: () => load() }, '刷新'),
      ]),
    ]);
  }

  function save() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({
        name: state.name, chapter: state.chapter,
      }));
    } catch (e) { /* 忽略 */ }
  }

  async function load() {
    if (!state.name) return;
    try {
      state.data = await Versions.get(state.name, state.chapter);
    } catch (e) {
      state.data = null;
      toast('读取版本失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderLatest();
    renderSnaps();
    renderVariants();
  }

  function renderHead() {
    const d = state.data;
    if (!d) {
      mount(head, [el('p', { class: 'muted' }, '没有版本数据')]);
      return;
    }

    mount(head, [
      el('h2', {}, '版本概览'),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))',
                 gap: '14px' },
      }, [
        kv('剧本版本', String(d.script_versions || 0)),
        kv('快照', String(d.snapshots || 0)),
        kv('镜头变体', String(d.shot_variant_total || 0)),
      ]),
    ]);
  }

  function renderLatest() {
    const d = state.data;
    const last = d && d.script_latest;
    if (!last) {
      mount(latestBox, [
        el('h2', {}, '当前剧本'),
        el('p', { class: 'muted' }, '还没有剧本版本'),
      ]);
      return;
    }

    mount(latestBox, [
      el('h2', {}, '当前剧本'),
      el('div', {
        style: { display: 'flex', gap: '10px', flexWrap: 'wrap',
                 marginBottom: '10px' },
      }, [
        tag(fmtTime(last.ts), 'var(--dim)'),
        tag(last.reason || '无原因', 'var(--blue)'),
        tag(fmtBytes(last.size), 'var(--dim)'),
        tag('sha1 ' + String(last.sha1 || '').slice(0, 10), 'var(--dim)'),
      ]),
      el('div', {
        class: 'muted',
        style: { fontSize: '12px', wordBreak: 'break-all' },
      }, '文件：' + (last.file || '—')),
    ]);
  }

  function renderSnaps() {
    const d = state.data;
    const list = (d && d.snapshot_list) || [];
    if (!list.length) {
      mount(snapBox, []);
      return;
    }

    mount(snapBox, [
      el('h2', {}, '快照（' + list.length + '）'),
      table([
        { key: 'ts', label: '时间', fmt: fmtTime },
        { key: 'name', label: '名称' },
        { key: 'note', label: '备注' },
        { key: 'image_count', label: '图片数' },
        { key: 'files', label: '文件', fmt: (v) => (v || []).join(' ') },
      ], list),
    ]);
  }

  function renderVariants() {
    const d = state.data;
    const vars = (d && d.shot_variants) || {};
    const keys = Object.keys(vars);
    if (!keys.length) {
      mount(varBox, []);
      return;
    }

    mount(varBox, [
      el('h2', {}, '镜头变体（' + keys.length + ' 镜）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '某个镜头重做过几次，这里能看到每一版。'),
      ...keys.slice(0, 40).map((shot) => el('details', {
        style: { marginTop: '8px' },
      }, [
        el('summary', {
          style: { cursor: 'pointer', fontSize: '13px' },
        }, '镜 ' + shot + '（' + (vars[shot] || []).length + ' 版）'),
        table([
          { key: 'ts', label: '时间', fmt: fmtTime },
          { key: 'file', label: '文件' },
          { key: 'note', label: '备注' },
        ], vars[shot] || []),
      ])),
    ]);
  }
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '18px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}

function tag(text, color) {
  return el('span', {
    style: {
      display: 'inline-block', padding: '1px 8px', borderRadius: '999px',
      fontSize: '11px', border: '1px solid ' + (color || 'var(--line)'),
      color: color || 'var(--dim)',
    },
  }, text);
}
