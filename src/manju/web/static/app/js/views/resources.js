/**
 * 资源页：磁盘上哪些东西可以清。
 *
 * 只做「建议」，不直接删。
 *   删除是不可逆的，必须人来确认；这个页面负责把「哪个体积大、
 *   为什么建议清、清起来安不安全」摆清楚。
 */
import { Resources } from '../api.js';
import { el, mount, table, toast } from '../utils.js';

// 渲染 资源页：磁盘上哪些东西可以清
export async function render(view) {
  const state = { data: null, kind: '' };

  const head = el('div', { class: 'panel' });
  const list = el('div', { class: 'panel' });
  mount(view, [head, list]);

  await load();

  async function load() {
    try {
      state.data = await Resources.list();
    } catch (e) {
      state.data = null;
      toast('读取资源失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderList();
  }

  function renderHead() {
    const d = state.data || {};
    const entries = d.entries || [];
    const byKind = d.by_kind || {};
    const totalMb = d.total_mb || entries.reduce(
      (s, e) => s + Number(e.size_mb || 0), 0);

    const kinds = Object.keys(byKind);

    mount(head, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '资源占用'),
        el('button', { class: 'ghost', onclick: () => load() }, '重新扫描'),
      ]),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(140px,1fr))',
                 gap: '14px', marginTop: '12px' },
      }, [
        kv('可清理项', String(entries.length)),
        kv('合计', Number(totalMb).toFixed(0) + ' MB',
          totalMb > 500 ? 'var(--warn)' : 'inherit'),
      ].concat(kinds.map((k) => kv(kindText(k),
        Number(byKind[k].size_mb || byKind[k] || 0).toFixed(0) + ' MB')))),
    ]);
  }

  function renderList() {
    const d = state.data || {};
    let entries = d.entries || [];

    const kinds = Array.from(new Set(entries.map((e) => e.kind))).filter(Boolean);

    if (state.kind) {
      entries = entries.filter((e) => e.kind === state.kind);
    }
    entries = entries.slice(0, 200);

    const sel = el('select', {
      style: { width: '150px' },
      onchange: (e) => { state.kind = e.target.value; renderList(); },
    }, [el('option', { value: '' }, '全部类型')].concat(
      kinds.map((k) => {
        const o = el('option', { value: k }, kindText(k));
        if (k === state.kind) o.selected = true;
        return o;
      })));

    const tbl = table([
      { key: 'kind', label: '类型', fmt: (v) => kindText(v) },
      { key: 'path', label: '路径', fmt: (v) => {
        const s = String(v || '');
        return s.length > 66 ? '…' + s.slice(-64) : s;
      } },
      { key: 'size_mb', label: 'MB',
        fmt: (v) => (Number(v) >= 1 ? Number(v).toFixed(0) : '<1') },
      { key: 'reason', label: '原因' },
      { key: 'safe', label: '安全性', fmt: (v) => safeText(v) },
    ], entries, '没有可清理的内容');

    mount(list, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 marginBottom: '12px', flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '建议清理（' + entries.length + '）'),
        el('div', { style: { marginLeft: 'auto' } }, [sel]),
      ]),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '这个页面只给建议，不会自动删。删除是不可逆的，需要你自己确认后再动手。'),
      tbl,
    ]);
  }
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '16px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}

function kindText(v) {
  const m = {
    large_project: '大项目', log: '日志', cache: '缓存',
    trash: '回收站', temp: '临时文件', snapshot: '快照',
  };
  return m[v] || String(v || '—');
}

function safeText(v) {
  const m = { safe: '安全', normal: '一般', aggressive: '激进' };
  return m[v] || String(v || '—');
}
