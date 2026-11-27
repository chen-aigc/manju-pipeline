/**
 * 剧情页：每一镜的「时序状态」——谁在场、什么情绪、穿什么、什么地方、什么光。
 *
 * 这个状态是第三层记忆（L3）的可见部分：
 *   出下一镜时，系统会参考上一镜的状态来保持连贯。
 *   这一页让你看到系统到底记了什么、有没有记错的。
 *
 * 为什么值得单独一页：
 *   「镜 6 他还在生气，镜 7 突然笑了」这种断层，光看图看不出来，
 *   但看这张表一眼就能发现情绪没有过渡。
 */
import { Story, Projects } from '../api.js';
import { el, mount, toast, fmtTime } from '../utils.js';

const STORE_KEY = 'manju_story_target';

// 渲染 剧情页：每一镜的「时序状态」——谁在场、什么情绪、穿什么、什么地方、什么光
export async function render(view) {
  const state = {
    projects: [], name: '', chapter: 1, data: null, filter: '',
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
      state.data = await Story.get(state.name, state.chapter);
    } catch (e) {
      state.data = null;
      toast('读取剧情状态失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderList();
  }

  function renderHead() {
    const d = state.data;
    if (!d) {
      mount(head, [el('p', { class: 'muted' }, '没有剧情状态')]);
      return;
    }
    const shots = d.shots || {};
    const keys = Object.keys(shots);

    // 统计有几镜记录了情绪 / 服装 / 光线
    let withEmotion = 0;
    let withCloth = 0;
    let withLight = 0;
    keys.forEach((k) => {
      const s = shots[k] || {};
      const chars = s.characters || {};
      if (Object.values(chars).some((c) => (c.emotion || '').trim())) {
        withEmotion += 1;
      }
      if (Object.values(chars).some(
        (c) => (c.clothing || '').trim()
          && c.clothing !== '（未指定）')) {
        withCloth += 1;
      }
      if ((s.light || '').trim()) withLight += 1;
    });

    mount(head, [
      el('h2', {}, '时序状态'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '每一镜记录在场角色、情绪、服装、场景、光线。'
        + '出下一镜时系统会参考它来保持连贯。'),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(130px,1fr))',
                 gap: '14px', marginTop: '10px' },
      }, [
        kv('镜头', String(keys.length)),
        kv('有情绪', withEmotion + '/' + keys.length,
          withEmotion === keys.length ? 'var(--accent)' : 'var(--warn)'),
        kv('有服装', withCloth + '/' + keys.length,
          withCloth ? 'var(--accent)' : 'var(--warn)'),
        kv('有光线', withLight + '/' + keys.length,
          withLight ? 'var(--accent)' : 'var(--warn)'),
        kv('状态文件', d.exists ? '有' : '无',
          d.exists ? 'var(--accent)' : 'var(--err)'),
      ]),
    ]);
  }

  function renderList() {
    const d = state.data || {};
    const shots = d.shots || {};
    const keys = Object.keys(shots).sort();

    if (!keys.length) {
      mount(list, [
        el('h2', {}, '每镜状态'),
        el('p', { class: 'muted' }, '还没有记录'),
      ]);
      return;
    }

    const rows = keys.map((k) => {
      const s = shots[k] || {};
      const chars = s.characters || {};
      const emo = Object.entries(chars)
        .map(([n, c]) => n + (c.emotion ? '：' + c.emotion : ''))
        .join('；');
      const cloth = Object.entries(chars)
        .map(([n, c]) => n + (c.clothing && c.clothing !== '（未指定）'
          ? '：' + c.clothing : ''))
        .filter((x) => !x.endsWith('：'))
        .join('；');

      return {
        shot: k.replace('shot_', '#'),
        scene: s.scene || '—',
        chars: Object.keys(chars).join('、') || '—',
        emotion: emo || '—',
        clothing: cloth || '—',
        light: (s.light || '').trim() || '—',
        tod: s.time_of_day || '—',
        at: fmtTime(s.recorded_at),
        _noEmo: !emo,
      };
    });

    mount(list, [
      el('h2', {}, '每镜状态（' + keys.length + '）'),
      el('div', { class: 'scroll-box' }, [
        el('table', { class: 'tbl' }, [
          el('thead', {}, [el('tr', {}, [
            el('th', {}, '镜'), el('th', {}, '场景'), el('th', {}, '角色'),
            el('th', {}, '情绪'), el('th', {}, '服装'),
            el('th', {}, '光线'), el('th', {}, '时段'), el('th', {}, '记录时间'),
          ])]),
          el('tbody', {}, rows.map((r) => el('tr', {}, [
            el('td', { style: { fontWeight: '600' } }, r.shot),
            el('td', {}, r.scene),
            el('td', {}, r.chars),
            el('td', {
              style: { color: r._noEmo ? 'var(--dim)' : 'inherit' },
            }, r.emotion),
            el('td', {}, r.clothing),
            el('td', {}, r.light),
            el('td', {}, r.tod),
            el('td', { class: 'muted', style: { fontSize: '12px' } }, r.at),
          ]))),
        ]),
      ]),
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
