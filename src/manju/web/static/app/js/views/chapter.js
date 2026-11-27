/**
 * 成片页：一集的最终产出——视频、统计、成本、分镜、字幕。
 *
 * 三个性能上的选择：
 *   1. 分镜图一律走 /thumb/，不走 /media/。
 *      实测原图 1.4~3.1 MB，缩略图 36 KB。40 张原图就是 60~120 MB，
 *      手机打开直接卡死。
 *   2. 图片用 loading="lazy"，滚到才加载。
 *   3. 图片路径做两级回退：images → images_v2。
 *      这个项目两个目录混着用（水墨在 v2、厚涂在 images），
 *      不写回退会有一半是破图。
 */
import { Chapter, Logs } from '../api.js';
import { el, mount, toast, fmtTime, fmtBytes } from '../utils.js';

const STORE_KEY = 'manju_chapter_target';

// 当前打开的审片弹窗的关闭函数。切页面时要用它把弹窗收掉——
// 弹窗打开时往 document 上挂了 keydown 监听，不关就直接切页面，
// 监听会一直留着，按 Esc 会去操作已经不存在的 DOM。
let _lbClose = null;

// 渲染 成片页：一集的最终产出——视频、统计、成本、分镜、字幕
export async function render(view) {
  const state = {
    name: '',
    chapter: 1,
    data: null,
    logEvents: [],
    mode: 'grid1',   // grid1 单行 | grid2 双行 | list 列表
    eventFilter: 'bad',  // bad 仅异常 | all 全部
  };

  const bar = el('div', { class: 'panel' });
  const playerBox = el('div', { class: 'panel' });
  const statBox = el('div', { class: 'panel' });
  const costBox = el('div', { class: 'panel' });
  const todoBox = el('div', { class: 'panel' });
  const shotsBox = el('div', { class: 'panel' });
  const eventBox = el('div', { class: 'panel' });

  // 右栏：分镜固定高度（横向一条），事件吃掉剩下的高度。
  // 分镜改横向之后高度就定了（一张图的高度），不能再 flex:1，
  // 否则下面会空出来；反过来让事件区 flex:1 把剩余空间填满。
  const rightCol = el('div', {
    class: 'col',
    style: { display: 'flex', flexDirection: 'column', gap: '16px' },
  }, [shotsBox, eventBox]);
  shotsBox.style.flex = '0 0 auto';
  shotsBox.style.marginBottom = '0';
  shotsBox.style.display = 'flex';
  shotsBox.style.flexDirection = 'column';
  // 兜底：万一里层横向内容还是把 panel 撑宽，至少不要溢出到页面外
  shotsBox.style.minWidth = '0';
  shotsBox.style.overflow = 'hidden';
  eventBox.style.flex = '1';
  eventBox.style.minHeight = '0';
  eventBox.style.marginBottom = '0';
  eventBox.style.display = 'flex';
  eventBox.style.flexDirection = 'column';

  mount(view, [
    bar,
    el('div', { class: 'flex2' }, [
      // 左栏固定 360px（复用 components.css 里的 video-col-side），
      // 右栏吃掉剩余宽度。两栏各半时，340px 的视频被放进 ~700px 的栏里，
      // 四周全是空白，看起来比例失调。
      el('div', { class: 'col video-col-side' },
        [playerBox, statBox, costBox, todoBox]),
      rightCol,
    ]),
  ]);

  // 从上次选择恢复
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
    if (saved.name) {
      state.name = saved.name;
      state.chapter = saved.chapter || 1;
    }
  } catch (e) { /* 忽略 */ }

  await loadProjectsThenData();

  async function loadProjectsThenData() {
    const projects = await getProjects();
    if (!state.name && projects.length) state.name = projects[0];
    renderBar(projects);
    await loadData();
  }

  async function getProjects() {
    try {
      const d = await Chapter.projects();
      const arr = Array.isArray(d) ? d : (d.projects || []);
      return arr.map((p) => (typeof p === 'string' ? p : p.name))
        .filter(Boolean);
    } catch (e) {
      return [];
    }
  }

  function renderBar(projects) {
    if (!projects.length) {
      mount(bar, [el('p', { class: 'muted' }, '还没有项目')]);
      return;
    }

    const projSel = el('select', {
      style: { width: '220px' },
      onchange: async (e) => {
        state.name = e.target.value;
        state.chapter = 1;
        save();
        await loadData();
      },
    }, projects.map((n) => {
      const o = el('option', { value: n }, n);
      if (n === state.name) o.selected = true;
      return o;
    }));

    const chapSel = el('select', {
      style: { width: '120px' },
      onchange: async (e) => {
        state.chapter = Number(e.target.value);
        save();
        await loadData();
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
        el('button', { class: 'ghost', onclick: () => loadData() }, '刷新'),
      ]),
    ]);
  }

  function save() {
    try {
      localStorage.setItem(STORE_KEY,
        JSON.stringify({ name: state.name, chapter: state.chapter }));
    } catch (e) { /* 忽略 */ }
  }

  async function loadData() {
    if (!state.name) return;
    try {
      const [d, lg] = await Promise.all([
        Chapter.detail(state.name, state.chapter),
        Logs.chapter(state.name, state.chapter, 200).catch(() => null),
      ]);
      state.data = d;
      state.logEvents = (lg && lg.events) || [];
    } catch (e) {
      state.data = null;
      state.logEvents = [];
      toast('读取成片失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderPlayer();
    renderStats();
    renderCost();
    renderTodos();
    renderShots();
    renderEvents();
  }

  /* ---------------- 本集事件 ---------------- */

  function renderEvents() {
    const all = state.logEvents || [];
    if (!all.length) {
      mount(eventBox, [
        el('h2', {}, '本集事件'),
        el('p', { class: 'muted' }, '没有事件记录'),
      ]);
      return;
    }

    const isBad = (e) => e.status === 'failed' || e.status === 'degraded';
    const badCount = all.filter(isBad).length;

    // 默认只显示异常（降级/失败）。
    // 72 条全列出来要滚很久才到头，而真正需要看的就是那几条出问题的；
    // 想查完整过程再切到「全部」。
    const onlyBad = state.eventFilter !== 'all';
    let picked = onlyBad ? all.filter(isBad) : all;

    // 再兜一层上限：就算切到全部，也只渲染最近 120 条，
    // 避免一集几千条时浏览器卡死
    picked = picked.slice(-120);
    const recent = picked.reverse();

    const filterBtns = [
      { k: 'bad', label: '仅异常（' + badCount + '）' },
      { k: 'all', label: '全部（' + all.length + '）' },
    ].map((m) => el('button', {
      class: 'ghost' + ((state.eventFilter === 'all') === (m.k === 'all')
        ? ' on' : ''),
      onclick: () => {
        state.eventFilter = m.k;
        renderEvents();
      },
    }, m.label));

    const rows = recent.map((e) => ({
      ts: fmtTime(e.ts),
      stage: stageText(e.stage),
      shot: (e.shot === null || e.shot === undefined) ? '—' : ('#' + e.shot),
      provider: e.provider || '—',
      status: statusText(e.status),
      elapsed: e.elapsed ? Number(e.elapsed).toFixed(1) + 's' : '—',
      detail: e.detail || '',
      _bad: isBad(e),
    }));

    const tbl = el('div', {
      style: { flex: '1', minHeight: '0', minWidth: '0', overflow: 'auto',
               overscrollBehavior: 'auto' },
    },
      rows.length
        ? [el('table', { class: 'tbl' }, [
          el('thead', {}, [el('tr', {}, [
            el('th', {}, '时间'), el('th', {}, '阶段'), el('th', {}, '镜'),
            el('th', {}, '供应商'), el('th', {}, '状态'),
            el('th', {}, '耗时'), el('th', {}, '说明'),
          ])]),
          el('tbody', {}, rows.map((r) => el('tr', {}, [
            el('td', {}, r.ts), el('td', {}, r.stage), el('td', {}, r.shot),
            el('td', {}, r.provider),
            el('td', {
              style: {
                fontWeight: '600',
                color: r._bad ? 'var(--warn)' : 'var(--accent)',
              },
            }, r.status),
            el('td', {}, r.elapsed),
            el('td', { style: { maxWidth: '240px', overflow: 'hidden',
                                textOverflow: 'ellipsis' } }, r.detail),
          ]))),
        ])]
        : [el('p', { class: 'muted' }, '没有异常事件')]);

    mount(eventBox, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 marginBottom: '12px', flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '本集事件'),
        el('span', { class: 'muted' }, '显示 ' + recent.length + ' 条'),
        el('div', { style: { marginLeft: 'auto', display: 'flex',
                             gap: '6px' } }, filterBtns),
      ]),
      tbl,
    ]);

    // 鼠标停在事件区上时，滚轮优先滚这个表；移出去立即停。
    attachWheelScroll(tbl, 'y');
  }

  /* ---------------- 播放器 ---------------- */

  function renderPlayer() {
    const d = state.data;
    if (!d) {
      mount(playerBox, [el('p', { class: 'muted' }, '没有数据')]);
      return;
    }

    const title = d.name + ' 第 ' + d.chapter + ' 集';
    const children = [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap', marginBottom: '10px' },
      }, [
        el('h2', { style: { margin: '0' } }, title),
        chip(d.video ? '已成片' : '未成片',
          d.video ? 'var(--accent)' : 'var(--dim)'),
      ]),
    ];

    if (d.video && d.video_url) {
      // 复用 .video-box：9:16 固定比例、高度 525px、居中。
      // 竖屏片用固定比例框比给 video 写死宽高更稳——
      // 换一集换成横屏片也不会变形。
      const box = el('div', { class: 'video-box' });
      const v = el('video', {
        controls: 'controls',
        playsinline: 'playsinline',
        preload: 'metadata',
        style: {
          width: '100%',
          height: '100%',
          objectFit: 'contain',
          display: 'block',
          background: 'var(--video-bg)',
          borderRadius: '8px',
        },
      });
      v.src = d.video_url;
      box.appendChild(v);
      children.push(box);
    } else {
      children.push(el('div', {
        style: { padding: '40px 16px', textAlign: 'center',
                 background: 'var(--panel2)', borderRadius: '8px',
                 color: 'var(--dim)' },
      }, [
        el('p', { style: { fontSize: '15px', marginBottom: '6px' } },
          '这一集还没有合成成片'),
        el('p', { style: { fontSize: '12px' } },
          '分镜和素材在右侧，跑完剪辑阶段后视频会出现在这里'),
      ]));
    }

    // 下载按钮（有才显示）
    const links = [];
    if (d.video && d.video_url) {
      links.push(el('a', {
        class: 'ghost',
        href: d.video_url,
        download: '',
        style: { textDecoration: 'none', padding: '7px 14px' },
      }, '⬇ 下载视频'));
    }
    if (links.length) {
      children.push(el('div', {
        style: { marginTop: '12px', display: 'flex', gap: '8px',
                 flexWrap: 'wrap' },
      }, links));
    }

    mount(playerBox, children);
  }

  /* ---------------- 统计 ---------------- */

  function renderStats() {
    const d = state.data;
    if (!d) { mount(statBox, []); return; }

    const shots = d.shots || [];
    const withImg = shots.filter((s) => s.image).length;
    const withVid = shots.filter((s) => s.video).length;

    mount(statBox, [
      el('h2', {}, '统计'),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(110px,1fr))',
                 gap: '14px' },
      }, [
        kv('镜头', String(shots.length)),
        kv('有图', withImg + '/' + shots.length,
          withImg === shots.length ? 'var(--accent)' : 'var(--warn)'),
        kv('有视频', withVid + '/' + shots.length),
        kv('时长', (d.video_duration || 0).toFixed(1) + 's'),
        // video_size 后端给的是字节，要按字节格式化，不能直接当 MB
        kv('体积', fmtBytes(d.video_size)),
      ]),
    ]);
  }

  /* ---------------- 成本 ---------------- */

  function renderCost() {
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
  }

  /* ---------------- 待办 ---------------- */

  function renderTodos() {
    const d = state.data;
    if (!d) { mount(todoBox, []); return; }

    const todos = d.todos || [];
    const children = [el('h2', {}, '待处理（' + todos.length + '）')];

    if (!todos.length) {
      children.push(el('p', { class: 'muted' }, '没有待处理项'));
    } else {
      children.push(el('ul', {
        style: { margin: '8px 0 0 18px', fontSize: '13px',
                 lineHeight: '1.9' },
      }, todos.slice(0, 20).map((t) => el('li', {},
        typeof t === 'string' ? t
          : (t.text || t.title || t.reason || JSON.stringify(t))))));
    }
    mount(todoBox, children);
  }

  /* ---------------- 分镜 ---------------- */

  function renderShots() {
    const d = state.data;
    if (!d) { mount(shotsBox, []); return; }

    const shots = d.shots || [];

    const modeBtns = [
      { k: 'grid1', label: '单行' },
      { k: 'grid2', label: '双行' },
      { k: 'list', label: '列表' },
    ].map((m) => el('button', {
      class: 'ghost' + (state.mode === m.k ? ' on' : ''),
      onclick: () => { state.mode = m.k; renderShots(); },
    }, m.label));

    const head = el('div', {
      style: { display: 'flex', alignItems: 'center', gap: '10px',
               marginBottom: '12px', flexWrap: 'wrap' },
    }, [
      el('h2', { style: { margin: '0' } }, '分镜'),
      el('span', { class: 'muted' }, shots.length + ' 镜'),
      el('div', { style: { marginLeft: 'auto', display: 'flex', gap: '6px' } },
        modeBtns),
    ]);

    let inner;
    if (state.mode === 'list') {
      inner = renderList(shots);
    } else {
      const rows = state.mode === 'grid2' ? 2 : 1;
      inner = renderGrid(shots, rows);
    }

    // 分镜区高度跟着行数变（单行 ~310px、双行 ~620px），
    // 事件区 flex:1 自动吃掉剩下的高度，两栏总高始终一致。
    const body = el('div', {
      style: { flex: '1', minHeight: '0', minWidth: '0',
               overflow: 'auto', paddingRight: '4px' },
    }, [inner]);

    mount(shotsBox, [head, body]);
  }

  function renderGrid(shots, rows) {
    // 用 CSS grid 的 column 流：一行/两行由 gridTemplateRows 决定，
    // 横向溢出交给 overflow-x。
    // 为什么不用 flex + column wrap：那需要固定 height 才换列，
    // 而 height 里还得预留横向滚动条的高度，不同浏览器不一致，
    // 经常出现「最后一列被挤到下面」。grid 按行数自动算，不用猜。
    const wrap = el('div', {
      style: {
        display: 'grid',
        gridAutoFlow: 'column',
        gridTemplateRows: 'repeat(' + rows + ', auto)',
        gridAutoColumns: '168px',
        gap: '8px',
        overflowX: 'auto',
        overflowY: 'hidden',
        paddingBottom: '10px',
        minWidth: '0',
      },
    });

    shots.forEach((s) => {
      const cell = el('div', {
        style: { position: 'relative', borderRadius: '6px',
                 overflow: 'hidden', background: 'var(--panel2)',
                 cursor: 'pointer' },
        title: '镜' + s.index + (s.text ? '  ' + s.text : ''),
      });

      if (s.image) {
        const img = el('img', {
          loading: 'lazy',
          style: { width: '100%', display: 'block', aspectRatio: '9/16',
                   objectFit: 'cover' },
        });
        // 两级回退：images → images_v2
        img.dataset.try = '0';
        img.src = thumbUrl(state.name, state.chapter, s.index, 'images');
        img.addEventListener('error', () => {
          if (img.dataset.try === '0') {
            img.dataset.try = '1';
            img.src = thumbUrl(state.name, state.chapter, s.index, 'images_v2');
          } else {
            img.style.display = 'none';
            cell.appendChild(placeholderBox());
          }
        });
        cell.appendChild(img);
      } else {
        cell.appendChild(placeholderBox());
      }

      // 角标：镜号
      cell.appendChild(el('div', {
        style: { position: 'absolute', left: '4px', top: '4px',
                 background: 'rgba(0,0,0,.55)', color: '#fff',
                 fontSize: '11px', padding: '1px 6px', borderRadius: '4px' },
      }, '#' + s.index));

      // 有视频的加个播放角标
      if (s.video) {
        cell.appendChild(el('div', {
          style: { position: 'absolute', right: '4px', top: '4px',
                   background: 'rgba(22,163,74,.85)', color: '#fff',
                   fontSize: '10px', padding: '1px 5px', borderRadius: '4px' },
        }, '▶'));
      }

      cell.addEventListener('click', () => {
        openLightbox(shots, s.index);
      });

      wrap.appendChild(cell);
    });
    // 滚轮转横向：只有鼠标停在分镜区上时才生效。
    // 鼠标在外面时页面正常竖滚，不会因为路过这一条就被卡住。
    // 滚到头（最左/最右）也放行，否则整页就滚不动了——这种情况
    // 在分镜只有几镜、一屏能放下时特别容易碰到。
    attachWheelScroll(wrap, 'x');

    return wrap;
  }

  /** 无图时的占位块，高度和 9:16 缩略图一致，避免整行高低不齐。 */
  function placeholderBox() {
    return el('div', {
      style: { aspectRatio: '9/16', display: 'flex',
               alignItems: 'center', justifyContent: 'center',
               color: 'var(--dim)', fontSize: '12px' },
    }, '无图');
  }

  /* ---------------- 审片器（页内弹窗） ---------------- */

  /**
   * 点分镜时在页面内弹出大图，不跳新标签。
   *
   * 为什么不再用 window.open：
   *   新标签页里只有一张裸图，看不到镜号、台词，也不能接着看下一张，
   *   审片时来回切标签很麻烦。
   *
   * 为什么图片要两级回退：
   *   这一集两个目录混着用（水墨在 images_v2、厚涂在 images），
   *   而且镜 22 以后只有 images 里有。写死一个目录就会出现
   *   「点了打不开」——刚才 shot_28 就是这样 404 的。
   */
  function openLightbox(shots, startIdx) {
    let cur = shots.findIndex((x) => x.index === startIdx);
    if (cur < 0) cur = 0;

    const overlay = el('div', {
      style: {
        position: 'fixed', inset: '0', zIndex: '999',
        background: 'rgba(0,0,0,.82)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        flexDirection: 'column', gap: '10px', padding: '20px',
      },
    });

    const img = el('img', {
      style: {
        maxWidth: 'min(92vw, 620px)', maxHeight: '78vh',
        objectFit: 'contain', borderRadius: '8px',
        background: '#111',
      },
    });

    const caption = el('div', {
      style: { color: '#ddd', fontSize: '13px', textAlign: 'center',
               maxWidth: '80vw', lineHeight: '1.6' },
    });

    const counter = el('div', {
      style: { color: '#999', fontSize: '12px' },
    });

    // 左右按钮
    const btnPrev = el('button', {
      class: 'ghost',
      style: { position: 'fixed', left: '18px', top: '50%',
               transform: 'translateY(-50%)', fontSize: '20px',
               padding: '10px 14px' },
      onclick: () => go(-1),
    }, '‹');

    const btnNext = el('button', {
      class: 'ghost',
      style: { position: 'fixed', right: '18px', top: '50%',
               transform: 'translateY(-50%)', fontSize: '20px',
               padding: '10px 14px' },
      onclick: () => go(1),
    }, '›');

    const btnClose = el('button', {
      class: 'ghost',
      style: { position: 'fixed', right: '18px', top: '18px',
               fontSize: '16px' },
      onclick: close,
    }, '✕');

    overlay.appendChild(img);
    overlay.appendChild(caption);
    overlay.appendChild(counter);

    document.body.appendChild(overlay);
    document.body.appendChild(btnPrev);
    document.body.appendChild(btnNext);
    document.body.appendChild(btnClose);

    function show() {
      const s = shots[cur];
      if (!s) return;
      caption.textContent = (s.text || '').trim() || '（无台词）';
      counter.textContent = '镜 ' + s.index + ' · ' + (cur + 1)
        + ' / ' + shots.length;

      // 两级尝试：images_v2 → images
      const tries = [
        mediaUrl(state.name, state.chapter, s.index, 'images_v2'),
        mediaUrl(state.name, state.chapter, s.index, 'images'),
      ];
      let i = 0;
      img.onerror = () => {
        i += 1;
        if (i < tries.length) {
          img.src = tries[i];
        } else {
          img.onerror = null;
          img.alt = '这一镜没有图片';
          caption.textContent = '镜 ' + s.index + '：图片文件不存在';
        }
      };
      img.src = tries[i];

      btnPrev.style.opacity = cur === 0 ? '.3' : '1';
      btnNext.style.opacity = cur === shots.length - 1 ? '.3' : '1';
    }

    function go(delta) {
      const next = cur + delta;
      if (next < 0 || next >= shots.length) return;
      cur = next;
      show();
    }

    function close() {
      document.removeEventListener('keydown', onKey);
      if (_lbClose === close) _lbClose = null;
      overlay.remove();
      btnPrev.remove();
      btnNext.remove();
      btnClose.remove();
    }

    function onKey(e) {
      if (e.key === 'Escape') close();
      else if (e.key === 'ArrowLeft') go(-1);
      else if (e.key === 'ArrowRight') go(1);
    }

    document.addEventListener('keydown', onKey);
    _lbClose = close;   // 登记：切页面时会被 render 的 cleanup 调走
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) close();   // 点空白处关掉
    });

    show();
  }

  function renderList(shots) {
    const rows = shots.map((s) => ({
      idx: '#' + s.index,
      type: s.shot_type || '',
      scene: s.scene || '',
      text: s.text || '',
      img: s.image ? '有' : '无',
      vid: s.video ? '有' : '无',
      _img: s.image,
      _vid: s.video,
    }));

    const tbl = el('div', { class: 'scroll-box' },
      [el('table', { class: 'tbl' }, [
        el('thead', {}, [el('tr', {}, [
          el('th', {}, '镜'), el('th', {}, '景别'), el('th', {}, '场景'),
          el('th', {}, '台词'), el('th', {}, '图'), el('th', {}, '视频'),
        ])]),
        el('tbody', {}, rows.map((r) => el('tr', {}, [
          el('td', {}, r.idx), el('td', {}, r.type), el('td', {}, r.scene),
          el('td', { style: { maxWidth: '260px', overflow: 'hidden',
                              textOverflow: 'ellipsis' } }, r.text),
          el('td', { style: { color: r._img ? 'var(--accent)' : 'var(--dim)' } },
            r.img),
          el('td', { style: { color: r._vid ? 'var(--accent)' : 'var(--dim)' } },
            r.vid),
        ]))),
      ])]);

    return tbl;
  }

  // 离场清理：切到别的页面时把还开着的审片弹窗收掉。
  // 不返回这个的话，弹窗打开状态下点导航，keydown 监听会一直挂在
  // document 上，按 Esc 就去操作已经不在的 DOM 了。
  return () => {
    if (_lbClose) {
      try { _lbClose(); } catch (e) { /* 忽略 */ }
      _lbClose = null;
    }
  };
}

/* ---------------- 工具 ---------------- */

function thumbUrl(name, chapter, idx, dir) {
  return '/thumb/' + encodeURIComponent(name)
    + '/chapter_' + String(chapter).padStart(3, '0')
    + '/' + dir + '/shot_' + String(idx).padStart(2, '0') + '.png';
}

function mediaUrl(name, chapter, idx, dir) {
  return '/media/' + encodeURIComponent(name)
    + '/chapter_' + String(chapter).padStart(3, '0')
    + '/' + dir + '/shot_' + String(idx).padStart(2, '0') + '.png';
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '15px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}

function chip(text, color) {
  return el('span', {
    style: {
      display: 'inline-block', padding: '2px 10px', borderRadius: '999px',
      fontSize: '12px', border: '1px solid ' + color,
      color: color,
    },
  }, text);
}

function stageText(k) {
  const m = {
    script: '剧本', image: '出图', video: '视频', tts: '配音',
    bgm: '配乐', edit: '剪辑', report: '报告', audio: '音频',
  };
  return m[k] || String(k || '—');
}

/**
 * 给可滚动容器装上「悬停接管滚轮、移到边界放行、移出即停」的行为。
 *
 * 为什么需要：
 *   默认情况下滚轮在可滚动元素上会滚动该元素，滚到头之后浏览器
 *   会把剩余滚动「链」给父级——这个行为本身没错，但不同浏览器、
 *   不同嵌套层次下表现不一致，经常出现两种坏体验：
 *     · 鼠标只是路过，页面就被卡住滚不动
 *     · 元素明明还能滚，滚轮却先把页面滚走了
 *
 *   这里显式接管：只有到边界才放行，其余时候精确控制滚动量。
 *
 * 为什么还要盯 mouseenter/mouseleave：
 *   有些系统开了「平滑滚动」，一次滚轮会被拆成几十毫秒的连续小增量。
 *   鼠标快速移出后，这些增量还会继续把内容推一段，看起来像是
 *   「手已经拿开了还在翻」。所以移出时显式把 scroll 位置重设一次，
 *   强制打断进行中的平滑滚动。
 *
 * @param {HTMLElement} el
 * @param {'x'|'y'} axis  'x' = 横向，'y' = 纵向
 */
function attachWheelScroll(node, axis) {
  let hovering = false;

  // 1) 关掉平滑滚动：系统设置会把一次滚轮拆成一段动画
  node.style.scrollBehavior = 'auto';
  // 2) 阻止滚动链：本元素滚到头之后不要把剩余滚动传给页面。
  //    contain = 只在内部消化，不冒泡到父级；配合下面的放行逻辑，
  //    效果是「在这里滚就只滚这里，滚到头也不牵动页面」。
  node.style.overscrollBehavior = 'contain';

  node.addEventListener('mouseenter', () => { hovering = true; });

  node.addEventListener('mouseleave', () => {
    hovering = false;
    // 记下当前位置再原样写回，强制中断进行中的平滑/惯性滚动
    const cur = axis === 'x' ? node.scrollLeft : node.scrollTop;
    if (axis === 'x') node.scrollTo({ left: cur, behavior: 'instant' });
    else node.scrollTo({ top: cur, behavior: 'instant' });
  });

  node.addEventListener('wheel', (e) => {
    // 鼠标不在里面就不管。正常 wheel 不会在元素上触发，
    // 但触控板惯性的残余增量可能还在，这里兜一层。
    if (!hovering) return;

    // 触控板的横向手势交给浏览器原生处理，不干预
    if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;

    const max = axis === 'x'
      ? node.scrollWidth - node.clientWidth
      : node.scrollHeight - node.clientHeight;
    if (max <= 0) return;   // 没得滚，别拦

    const pos = axis === 'x' ? node.scrollLeft : node.scrollTop;
    const atStart = pos <= 0;
    const atEnd = pos >= max - 1;
    const down = e.deltaY > 0;

    // 注意：这里到边界时也是 preventDefault —— 配合 overcrroll-behavior: contain
    // 的效果就是「滚到头就停住」，不会顺势把页面也带走。
    e.preventDefault();

    if ((down && atEnd) || (!down && atStart)) return;

    if (axis === 'x') node.scrollLeft += e.deltaY;
    else node.scrollTop += e.deltaY;
  }, { passive: false });
}

function statusText(s) {
  const m = {
    done: '完成', failed: '失败', stale: '已中断', running: '运行中',
    queued: '排队中', pending: '等待中', cancelled: '已取消',
    paused: '已暂停', ok: '正常', degraded: '降级', skipped: '跳过',
  };
  return m[s] || String(s || '—');
}
