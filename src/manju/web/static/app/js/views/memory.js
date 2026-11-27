/**
 * 记忆页：这套管线的「长期记忆」里到底存了什么。
 *
 * 三块内容按重要性排：
 *   角色 —— 跨镜一致性的根。外貌描述 + 固定 seed + 参考图。
 *   道具 —— 跨镜一致性的第二根。哪几镜要出现、长什么样。
 *   其它 —— 世界观 / 剧情 / 视觉资产 / 制作状态，有就列，没有就跳过。
 *
 * 只读展示。改记忆要走专门的接口，这里不提供编辑——
 * memory.json 是全局共享的，误改会污染所有后续生成。
 */
import { Memory, Projects } from '../api.js';
import { el, mount, toast } from '../utils.js';

const STORE_KEY = 'manju_memory_target';

// 渲染 记忆页：这套管线的「长期记忆」里到底存了什么
export async function render(view) {
  const state = {
    projects: [],
    name: '',
    data: null,
    // 每个 section 各自记视图模式：friendly 友好 / json 原始
    otherMode: {},
  };

  const bar = el('div', { class: 'panel' });
  const charBox = el('div', { class: 'panel' });
  const propBox = el('div', { class: 'panel' });
  const otherBox = el('div', { class: 'panel' });
  mount(view, [bar, charBox, propBox, otherBox]);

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
      state.data = await Memory.get(state.name);
    } catch (e) {
      state.data = null;
      toast('读取记忆失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderChars();
    renderProps();
    renderOthers();
  }

  /* ---------------- 角色 ---------------- */

  function renderChars() {
    const d = state.data || {};
    const chars = d.characters || {};
    const names = Object.keys(chars);

    const children = [
      el('h2', {}, '角色（' + names.length + '）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '这是跨镜一致性的根：外貌描述每次生成都会带上，seed 保证同一张脸，'
        + '参考图在出图时作为 image 传进去。'),
    ];

    if (!names.length) {
      children.push(el('p', { class: 'muted' }, '还没有角色记忆'));
      mount(charBox, children);
      return;
    }

    names.forEach((n) => {
      const c = chars[n] || {};
      const hasRef = !!c.ref_image;
      const hasEn = !!(c.appearance_en || '').trim();

      children.push(el('div', {
        style: { padding: '14px 0', borderTop: '1px solid var(--line)' },
      }, [
        el('div', {
          style: { display: 'flex', alignItems: 'center', gap: '10px',
                   flexWrap: 'wrap' },
        }, [
          el('strong', {}, n),
          tag('seed ' + (c.seed ?? '—'), 'var(--dim)'),
          tag(hasRef ? '有参考图' : '无参考图',
            hasRef ? 'var(--accent)' : 'var(--warn)'),
          tag(hasEn ? '有英文外貌' : '缺英文外貌',
            hasEn ? 'var(--accent)' : 'var(--warn)'),
        ]),
        c.appearance_prompt
          ? el('div', { style: { marginTop: '8px', fontSize: '13px' } }, [
            el('span', { class: 'muted' }, '中文：'),
            el('span', {}, c.appearance_prompt),
          ])
          : null,
        c.appearance_en
          ? el('div', { style: { marginTop: '4px', fontSize: '13px' } }, [
            el('span', { class: 'muted' }, '英文：'),
            el('span', {}, c.appearance_en),
          ])
          : null,
        c.ref_image
          ? el('div', {
            class: 'muted',
            style: { marginTop: '4px', fontSize: '12px',
                     wordBreak: 'break-all' },
          }, '参考图：' + c.ref_image)
          : null,
      ]));
    });

    mount(charBox, children);
  }

  /* ---------------- 道具 ---------------- */

  function renderProps() {
    const d = state.data || {};
    const props = d.props || {};
    const names = Object.keys(props);

    const children = [
      el('h2', {}, '道具（' + names.length + '）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '只收「跨镜重复出现」的道具。出图时按这一镜的 props_in_frame '
        + '精确匹配，不会把所有道具都塞进去。'),
    ];

    if (!names.length) {
      children.push(el('p', { class: 'muted' }, '还没有道具记忆'));
      mount(propBox, children);
      return;
    }

    // 按出现次数降序
    const sorted = names.slice().sort(
      (a, b) => (props[b].count || 0) - (props[a].count || 0));

    sorted.forEach((n) => {
      const p = props[n] || {};
      const shots = (p.shots || []).slice(0, 20);
      children.push(el('div', {
        style: { padding: '12px 0', borderTop: '1px solid var(--line)' },
      }, [
        el('div', {
          style: { display: 'flex', alignItems: 'center', gap: '10px',
                   flexWrap: 'wrap' },
        }, [
          el('strong', {}, n),
          tag((p.count || 0) + ' 镜', 'var(--blue)'),
          p.appearance ? null : tag('缺外观', 'var(--warn)'),
        ]),
        p.appearance
          ? el('div', { style: { marginTop: '6px', fontSize: '13px' } },
            p.appearance)
          : el('div', { class: 'muted', style: { marginTop: '6px',
                                                 fontSize: '12px' } },
            '没有外观描述，出图时只给名字'),
        shots.length
          ? el('div', {
            class: 'muted',
            style: { marginTop: '4px', fontSize: '12px' },
          }, '出现：' + shots.map((s) => '#' + s).join(' ')
            + ((p.shots || []).length > 20
              ? ' … 共 ' + p.shots.length + ' 镜' : ''))
          : null,
      ]));
    });

    mount(propBox, children);
  }

  /* ---------------- 其它 ---------------- */

  function renderOthers() {
    const d = state.data || {};
    const sections = [
      { key: 'world', label: '世界观', hint: '地点、势力、规则' },
      { key: 'plot', label: '剧情', hint: '时间线、摘要、伏笔' },
      { key: 'visual', label: '视觉资产', hint: '参考图、已验证的好图' },
      { key: 'production', label: '制作状态', hint: '每集进度、失败记录' },
    ];

    const children = [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '其它记忆'),
        el('button', {
          class: 'ghost',
          style: { marginLeft: 'auto', fontSize: '12px' },
          onclick: () => {
            // 全部展开 / 全部收起，按当前状态判断
            const all = otherBox.querySelectorAll('details');
            const anyOpen = Array.from(all).some((det) => det.open);
            all.forEach((det) => { det.open = !anyOpen; });
          },
        }, '全部展开/收起'),
      ]),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '默认用「友好」视图，把内容摊平成能读的句子；'
        + '要看原始结构就切到「JSON」。点标题可以收起。'),
    ];

    sections.forEach((sec) => {
      const v = d[sec.key];
      const blank = isBlank(v);

      const mode = state.otherMode[sec.key] || 'friendly';

      const body = el('div', { style: { marginTop: '8px' } });

      // 空 section 不隐藏，给一句话说明。
      // 完全隐藏会让人以为「系统没有这个记忆类别」，其实是「这一类还没数据」，
      // 这两件事对使用者来说差别很大。
      if (blank) {
        body.appendChild(el('p', { class: 'muted',
                                   style: { fontSize: '13px' } },
          '还没有记录'));
      } else {
        const btnFriendly = el('button', {
          class: 'ghost' + (mode === 'friendly' ? ' on' : ''),
          style: { fontSize: '12px', padding: '2px 10px' },
          onclick: () => {
            state.otherMode[sec.key] = 'friendly';
            renderOthers();
          },
        }, '友好');

        const btnJson = el('button', {
          class: 'ghost' + (mode === 'json' ? ' on' : ''),
          style: { fontSize: '12px', padding: '2px 10px' },
          onclick: () => {
            state.otherMode[sec.key] = 'json';
            renderOthers();
          },
        }, 'JSON');

        body.appendChild(el('div', {
          style: { display: 'flex', gap: '6px', marginBottom: '8px' },
        }, [btnFriendly, btnJson]));

        if (mode === 'json') {
          body.appendChild(el('pre', {
            style: {
              padding: '10px', borderRadius: '6px',
              background: 'var(--panel2)', fontSize: '12px',
              whiteSpace: 'pre-wrap', wordBreak: 'break-all',
              maxHeight: '300px', overflow: 'auto',
            },
          }, JSON.stringify(v, null, 2)));
        } else {
          body.appendChild(renderFriendly(v, 0));
        }
      }

      // 折叠箭头：之前为了去掉默认三角写了 list-style:none，
      // 结果完全看不出「这块可以点」。现在自己画一个，跟着展开状态换。
      const arrow = el('span', {
        style: { display: 'inline-block', width: '14px',
                 fontSize: '11px', color: 'var(--dim)' },
      }, '▸');

      const wrap = el('details', {
        style: { marginTop: '10px' },
        // 默认折叠。四块内容一次全铺开会把页面拉得很长，
        // 而多数时候只需要看其中一块。
        open: false,
      }, [
        el('summary', {
          style: { cursor: 'pointer', fontSize: '13px', listStyle: 'none',
                   display: 'flex', alignItems: 'baseline', gap: '4px' },
        }, [
          arrow,
          el('span', { style: { fontWeight: '600' } }, sec.label),
          el('span', { class: 'muted',
                       style: { marginLeft: '6px', fontSize: '12px' } },
            blank ? (sec.hint + ' · 空') : sec.hint),
        ]),
        body,
      ]);

      wrap.addEventListener('toggle', () => {
        arrow.textContent = wrap.open ? '▾' : '▸';
      });

      children.push(wrap);
    });

    mount(otherBox, children);
  }
}

/**
 * 递归判断「这里面到底有没有东西」。
 *
 * 和 `Object.keys(x).length === 0` 的区别：
 *   { locations: {}, factions: {}, rules: [] } —— 键有三个，但内容全是空。
 *   只看键数会认为「有内容」，于是渲染出一屏「（空）」。
 *
 * 注意 false 和 0 不算空，它们是有意义的取值。
 */
function isBlank(v) {
  if (v === null || v === undefined) return true;
  if (typeof v === 'string') return v.trim() === '';
  if (Array.isArray(v)) {
    if (!v.length) return true;
    return v.every(isBlank);
  }
  if (typeof v === 'object') {
    const keys = Object.keys(v);
    if (!keys.length) return true;
    return keys.every((k) => isBlank(v[k]));
  }
  return false;   // 数字、布尔值都算有内容
}

/**
 * 把任意 JSON 摊成能读的层级列表。
 *
 * 为什么不直接 JSON.stringify：
 *   memory.json 里 world/plot 这些是深嵌套结构，原文一屏全是引号和括号，
 *   非技术同事完全看不出内容。摊平之后：
 *     · 对象 → 「键：值」一行一个
 *     · 数组 → 「· 元素」一行一个
 *     · 空字段直接跳过（不占版面）
 */
function renderFriendly(val, depth) {
  depth = depth || 0;
  const indent = { marginLeft: (depth * 14) + 'px' };

  if (val === null || val === undefined || val === '') {
    return el('div', {});
  }

  if (typeof val !== 'object') {
    return el('div', {
      style: Object.assign({ fontSize: '13px', lineHeight: '1.9' }, indent),
    }, String(val));
  }

  if (Array.isArray(val)) {
    const items = val.filter((x) => !isBlank(x));
    if (!items.length) return el('div', {});
    const box = el('div', {});
    items.forEach((item) => {
      if (item === null || typeof item !== 'object') {
        box.appendChild(el('div', {
          style: { fontSize: '13px', lineHeight: '1.9' },
        }, '· ' + String(item)));
      } else {
        box.appendChild(el('div', {
          style: { fontSize: '13px', lineHeight: '1.9' },
        }, '·'));
        box.appendChild(renderFriendly(item, depth + 1));
      }
    });
    return el('div', { style: indent }, [box]);
  }

  const keys = Object.keys(val).filter((k) => !isBlank(val[k]));
  if (!keys.length) return el('div', {});

  const box = el('div', { style: indent });
  keys.forEach((k) => {
    const v = val[k];
    const isPrim = v === null || v === undefined || typeof v !== 'object';

    if (isPrim) {
      box.appendChild(el('div', {
        style: { fontSize: '13px', lineHeight: '1.9' },
      }, [
        el('span', { class: 'muted' }, k + '：'),
        el('span', {}, String(v)),
      ]));
    } else {
      box.appendChild(el('div', {
        style: { fontSize: '13px', fontWeight: '600', marginTop: '6px' },
      }, k));
      box.appendChild(renderFriendly(v, depth + 1));
    }
  });
  return box;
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
