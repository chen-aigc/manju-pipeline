/**
 * 素材页：每一镜的图片 / 视频 / 音频在不在、有几版、能不能换。
 *
 * 这是「人工干预」的入口：
 *   自动出的图不满意，可以从变体里换一版，或者自己传一张上去。
 *   换错了还能恢复原始版本。
 *
 * 为什么按镜而不是按文件列：
 *   一堆 shot_01.png / shot_01_v2.png 看不出哪张是哪一步的。
 *   按镜聚合后，一眼能看到「这一镜图有了、视频还没有」。
 */
import { Assets, Projects } from '../api.js';
import { el, mount, toast, fmtBytes } from '../utils.js';

const STORE_KEY = 'manju_assets_target';

// 渲染 素材页：每一镜的图片 / 视频 / 音频在不在、有几版、能不能换
export async function render(view) {
  const state = {
    projects: [], name: '', chapter: 1,
    data: null, expanded: {},
  };

  const bar = el('div', { class: 'panel' });
  const head = el('div', { class: 'panel' });
  const list = el('div', { class: 'panel' });
  mount(view, [bar, head, list]);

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
      state.data = await Assets.get(state.name, state.chapter);
    } catch (e) {
      state.data = null;
      toast('读取素材失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderList();
  }

  function renderHead() {
    const d = state.data || {};
    const s = d.summary || {};

    mount(head, [
      el('h2', {}, '素材完整度'),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))',
                 gap: '14px' },
      }, [
        kv('镜头', String(s.total ?? 0)),
        kv('有图', (s.with_still ?? 0) + '/' + (s.total ?? 0),
          s.missing ? 'var(--warn)' : 'var(--accent)'),
        kv('有视频', String(s.with_video ?? 0)),
        kv('有音频', String(s.with_audio ?? 0)),
        kv('缺图', String(s.missing ?? 0),
          s.missing ? 'var(--err)' : 'inherit'),
        kv('完整度', (s.complete_pct ?? 0).toFixed(0) + '%',
          (s.complete_pct ?? 0) >= 100 ? 'var(--accent)' : 'var(--warn)'),
      ]),
    ]);
  }

  function renderList() {
    const d = state.data || {};
    const shots = d.shots || [];

    if (!shots.length) {
      mount(list, [
        el('h2', {}, '分镜素材'),
        el('p', { class: 'muted' }, '没有素材记录'),
      ]);
      return;
    }

    const children = [
      el('h2', {}, '分镜素材（' + shots.length + '）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '点行展开，能看到这一镜的文件、变体数量。'),
    ];

    shots.forEach((s) => {
      const files = s.files || {};
      const still = files.still;
      const video = files.video;
      const audio = files.audio;

      const row = el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 padding: '10px 0', borderTop: '1px solid var(--line)',
                 cursor: 'pointer', flexWrap: 'wrap' },
        onclick: () => {
          state.expanded[s.shot_id] = !state.expanded[s.shot_id];
          renderList();
        },
      }, [
        el('span', { style: { fontWeight: '600', minWidth: '42px' } },
          '#' + s.index),
        el('span', { class: 'muted', style: { fontSize: '12px',
                                              minWidth: '60px' } },
          s.shot_type || '—'),
        el('span', { style: { fontSize: '12px', flex: '1 1 160px',
                              minWidth: '0' } },
          (s.characters || []).join('、') || '—'),
        badge('图', !!still, still ? still.variants : 0),
        badge('视频', !!video, video ? video.variants : 0),
        badge('音频', !!audio, audio ? audio.variants : 0),
        el('span', { class: 'muted', style: { fontSize: '12px' } },
          state.expanded[s.shot_id] ? '▲' : '▼'),
      ]);

      children.push(row);

      if (state.expanded[s.shot_id]) {
        children.push(renderDetail(s));
      }
    });

    mount(list, children);
  }

  function renderDetail(s) {
    const files = s.files || {};
    const box = el('div', {
      style: { padding: '10px 14px', marginBottom: '8px',
               background: 'var(--panel2)', borderRadius: '8px' },
    });

    if (s.narration) {
      box.appendChild(el('div', {
        style: { fontSize: '13px', marginBottom: '8px' },
      }, '旁白：' + s.narration));
    }
    if (s.act) {
      box.appendChild(el('div', {
        class: 'muted', style: { fontSize: '12px', marginBottom: '8px' },
      }, '动作：' + s.act));
    }

    const kinds = [
      ['still', '图片'], ['video', '视频'], ['audio', '音频'],
    ];
    let any = false;
    kinds.forEach(([k, label]) => {
      const f = files[k];
      if (!f) return;
      any = true;
      box.appendChild(el('div', {
        style: { display: 'flex', gap: '10px', fontSize: '12px',
                 padding: '4px 0', alignItems: 'baseline',
                 flexWrap: 'wrap' },
      }, [
        el('span', { style: { fontWeight: '600', minWidth: '40px' } }, label),
        el('span', { class: 'muted' }, f.name || ''),
        el('span', { class: 'muted' }, fmtBytes(f.size)),
        f.variants > 1
          ? el('span', { style: { color: 'var(--blue)' } },
            f.variants + ' 个变体')
          : null,
      ]));
    });

    if (!any) {
      box.appendChild(el('p', { class: 'muted' }, '这一镜没有任何文件'));
    }

    return box;
  }
}

function badge(label, ok, variants) {
  const color = ok ? 'var(--accent)' : 'var(--dim)';
  return el('span', {
    style: {
      display: 'inline-block', padding: '1px 8px', borderRadius: '999px',
      fontSize: '11px', border: '1px solid ' + color, color: color,
    },
  }, label + (ok ? (variants > 1 ? ' ×' + variants : '') : ' 无'));
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '16px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}
