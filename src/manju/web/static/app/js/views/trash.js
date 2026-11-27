/**
 * 回收站页：被删掉的东西还在不在、能不能恢复。
 *
 * 回收站是「删除后的缓冲区」——误删了还能捞回来，
 * 但过了保留期就会被真正清掉。这个页面把这件事摆明白：
 * 什么时候删的、原本在哪、多大、还剩几天。
 */
import { Trash } from '../api.js';
import { el, mount, table, fmtTime, fmtBytes, toast } from '../utils.js';

// 渲染 回收站页：被删掉的东西还在不在、能不能恢复
export async function render(view) {
  const state = { data: null, expanded: {} };

  const head = el('div', { class: 'panel' });
  const list = el('div', { class: 'panel' });
  mount(view, [head, list]);

  await load();

  async function load() {
    try {
      state.data = await Trash.list();
    } catch (e) {
      state.data = null;
      toast('读取回收站失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderList();
  }

  function renderHead() {
    const d = state.data || {};
    const items = d.items || [];
    const totalBytes = items.reduce((s, it) => {
      const sub = it.items || [];
      return s + sub.reduce((a, x) => a + Number(x.size || 0), 0);
    }, 0);

    mount(head, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '回收站'),
        el('button', { class: 'ghost', onclick: () => load() }, '刷新'),
      ]),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(140px,1fr))',
                 gap: '14px', marginTop: '12px' },
      }, [
        kv('批次', String(items.length)),
        kv('文件/目录数', String(items.reduce(
          (s, it) => s + (it.items || []).length, 0))),
        kv('占用', fmtBytes(totalBytes),
          totalBytes > 500 * 1024 * 1024 ? 'var(--warn)' : 'inherit'),
      ]),
    ]);
  }

  function renderList() {
    const d = state.data || {};
    const items = d.items || [];

    if (!items.length) {
      mount(list, [
        el('h2', {}, '回收站'),
        el('p', { class: 'muted' }, '回收站是空的'),
      ]);
      return;
    }

    const rows = items.map((it, i) => {
      const sub = it.items || [];
      const bytes = sub.reduce((a, x) => a + Number(x.size || 0), 0);
      return {
        idx: String(i + 1),
        ts: fmtTime(it.ts),
        op: it.op || '—',
        user: it.user || '—',
        note: it.note || '',
        count: String(sub.length),
        size: fmtBytes(bytes),
        _i: i,
        _sub: sub,
      };
    });

    mount(list, [
      el('h2', {}, '删除记录（' + items.length + ' 批）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '点任意一行展开，看这一批里具体删了哪些东西、原本在哪。'),
      table([
        { key: 'idx', label: '#' },
        { key: 'ts', label: '删除时间' },
        { key: 'op', label: '操作' },
        { key: 'user', label: '操作人' },
        { key: 'count', label: '条目' },
        { key: 'size', label: '大小' },
        { key: 'note', label: '备注' },
      ], rows),
      ...rows.map((r) => detailBlock(r, items)),
    ]);
  }

  function detailBlock(row, items) {
    const key = row._i;
    const it = items[key] || {};
    const sub = it.items || [];

    const isOpen = !!state.expanded[key];
    const box = el('div', {
      style: { marginTop: '6px', padding: isOpen ? '10px 12px' : '0',
               background: 'var(--panel2)', borderRadius: '6px',
               display: isOpen ? 'block' : 'none' },
    });

    if (isOpen) {
      if (!sub.length) {
        box.appendChild(el('p', { class: 'muted' }, '这一批没有条目记录'));
      } else {
        box.appendChild(table([
          { key: 'name', label: '名称' },
          { key: 'type', label: '类型' },
          { key: 'size', label: '字节',
            fmt: (v) => fmtBytes(v) },
          { key: 'orig', label: '原路径', fmt: (v) => {
            const s = String(v || '');
            return s.length > 60 ? '…' + s.slice(-58) : s;
          } },
        ], sub.slice(0, 100)));
      }
    }

    const toggle = el('button', {
      class: 'ghost',
      style: { marginTop: '6px', fontSize: '12px' },
      onclick: () => {
        state.expanded[key] = !state.expanded[key];
        renderList();
      },
    }, isOpen ? '收起 ▲' : '展开 ▼');

    const wrap = el('div', { style: { marginBottom: '8px' } });
    wrap.appendChild(toggle);
    wrap.appendChild(box);
    return wrap;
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
