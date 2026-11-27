/**
 * 快照页：回滚用的存档点。
 *
 * 快照和「版本」不是一回事：
 *   快照 = 整个工作目录的存档（剧本+状态+报告+配置+图片清单），能整体回退
 *   版本 = 单独某一份剧本的历史（见版本页）
 *
 * 这个页面只负责「查看有哪些快照、都存了什么」，
 * 回滚本身是有风险的操作，走专门的确认流程，不在这里做。
 */
import { Snapshots, Projects } from '../api.js';
import { el, mount, table, fmtTime, toast } from '../utils.js';

const STORE_KEY = 'manju_snap_target';

// 渲染 快照页：回滚用的存档点
export async function render(view) {
  const state = { projects: [], name: '', data: null };

  const bar = el('div', { class: 'panel' });
  const list = el('div', { class: 'panel' });
  mount(view, [bar, list]);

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

  function renderBar() {
    if (!state.projects.length) {
      mount(bar, [el('p', { class: 'muted' }, '还没有项目')]);
      return;
    }
    const sel = el('select', {
      style: { width: '220px' },
      onchange: async (e) => {
        state.name = e.target.value;
        try {
          localStorage.setItem(STORE_KEY,
            JSON.stringify({ name: state.name }));
        } catch (err) { /* 忽略 */ }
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

  async function load() {
    if (!state.name) return;
    try {
      state.data = await Snapshots.list(state.name);
    } catch (e) {
      state.data = null;
      toast('读取快照失败：' + e.message);
    }
    renderList();
  }

  function renderList() {
    const d = state.data || {};
    const snaps = d.snapshots || [];

    if (!snaps.length) {
      mount(list, [
        el('h2', {}, '快照'),
        el('p', { class: 'muted' }, '这个项目还没有快照'),
      ]);
      return;
    }

    const rows = snaps.map((s) => ({
      ts: fmtTime(s.ts),
      name: s.name || '—',
      chapter: s.chapter ? ('第' + s.chapter + '集') : '—',
      note: s.note || '',
      files: (s.files || []).length,
      images: s.image_count || 0,
      dir: s.dir || '',
    }));

    mount(list, [
      el('h2', {}, '快照（' + snaps.length + '）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '每一行是一个完整的存档点：剧本、状态、报告、配置、图片清单。'
        + '回滚会以它为基准恢复整个工作目录。'),
      table([
        { key: 'ts', label: '时间' },
        { key: 'name', label: '名称' },
        { key: 'chapter', label: '集' },
        { key: 'files', label: '文件数' },
        { key: 'images', label: '图片数' },
        { key: 'note', label: '备注' },
        { key: 'dir', label: '目录', fmt: (v) => {
          const s = String(v || '');
          return s.length > 40 ? s.slice(0, 38) + '…' : s;
        } },
      ], rows),
    ]);
  }
}
