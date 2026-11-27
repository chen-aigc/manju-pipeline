/**
 * 审核页：一集的三种质量检查结果 + 人工废图标记。
 *
 * 三块自动内容来自不同机制，放在一起看才有意义：
 *   1. 一致性巡检  —— 每张图和「群体的中位数」比，找出整体偏离的镜
 *   2. 批内聚类    —— 同一角色的镜互相比，找出「和同批角色都不像」的
 *   3. 三视图状态  —— 哪些角色有正面/侧/背，能不能拼图
 *
 * 第四块是人工过图：
 *   自动检查抓不到两类问题，只能靠人看 ——
 *     · 结构崩坏：IP-Adapter 权重过高时画面变双脸/涂抹块，
 *       方差和切头检测都判合格（实测 6 个 seed 有 1 张完全没脸，照样过关）
 *     · 细节漂移：同一角色发色从深青黑变亮青绿，技术上没毛病但观众看得出换人
 *   标完之后只需重跑被标的镜，不用整集重跑（一集 40 镜重跑要几十块）。
 *
 * 为什么放在一页：
 *   自动报告和人工判断本来就该互相印证 —— 报告说 OK 但你看着崩，
 *   那说明自动检查有盲区，这个信息比报告本身更有价值。
 */
import { Assets, Audit, Projects, Review, StateCheck } from '../api.js';
import { el, mount, table, toast } from '../utils.js';

const STORE_KEY = 'manju_audit_target';

// 渲染 审核页：一集的三种质量检查结果 + 人工废图标记
export async function render(view) {
  const state = {
    projects: [],
    name: '',
    chapter: 1,
    data: null,
    // 人工过图
    shots: [],          // [{index, shot_type, characters, still}]
    bad: new Set(),     // 被标记的镜号
    badReasons: {},     // 镜号 -> 备注
    onlyBad: false,     // 只看废图
    // 状态体检
    check: null,
  };

  // ---- 顶部选择器 ----
  const bar = el('div', { class: 'panel' });
  const summaryBox = el('div', { class: 'panel' });
  const healthBox = el('div', { class: 'panel' });
  const manualBox = el('div', { class: 'panel' });
  const consistBox = el('div', { class: 'panel' });
  const clusterBox = el('div', { class: 'panel' });
  const charBox = el('div', { class: 'panel' });

  mount(view, [bar, summaryBox, healthBox, manualBox, consistBox, clusterBox, charBox]);

  await loadProjects();
  renderBar();
  await load();

  /* ---------------- 顶部 ---------------- */

  async function loadProjects() {
    try {
      const d = await Projects.list();
      const arr = Array.isArray(d) ? d : (d.projects || []);
      state.projects = arr.map((p) => (typeof p === 'string' ? p : p.name))
        .filter(Boolean);
    } catch (e) {
      state.projects = [];
    }

    // 恢复上次选择
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
      if (saved.name && state.projects.includes(saved.name)) {
        state.name = saved.name;
        state.chapter = saved.chapter || 1;
      }
    } catch (e) { /* 忽略 */ }

    if (!state.name && state.projects.length) {
      state.name = state.projects[0];
    }
  }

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
        saveTarget();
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
        saveTarget();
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

  function saveTarget() {
    try {
      localStorage.setItem(STORE_KEY,
        JSON.stringify({ name: state.name, chapter: state.chapter }));
    } catch (e) { /* 忽略 */ }
  }

  /* ---------------- 拉数据 ---------------- */

  async function load() {
    if (!state.name) return;
    try {
      state.data = await Audit.chapter(state.name, state.chapter);
    } catch (e) {
      state.data = null;
      toast('读取审核结果失败：' + e.message);
    }
    await Promise.all([loadManual(), loadHealth()]);
    renderAll();
  }

  /**
   * 拉「人工过图」需要的数据：逐镜素材 + 已有的废图标记。
   *
   * 为什么两个接口都要：
   *   /api/assets  给的是「有哪些镜、每镜有没有图、什么景别」
   *   /api/review  给的是「哪几镜被人标成废图」
   *   合并后才有完整的过图列表。两个请求并行，省一个往返。
   *
   * 任一失败都不让整页挂掉 —— 审核页的自动报告部分仍然要看。
   */
  async function loadManual() {
    state.shots = [];
    state.bad = new Set();
    state.badReasons = {};

    const [assetsRes, reviewRes] = await Promise.allSettled([
      Assets.list(state.name, state.chapter),
      Review.list(state.name, state.chapter),
    ]);

    if (assetsRes.status === 'fulfilled' && assetsRes.value) {
      const d = assetsRes.value;
      const shots = Array.isArray(d.shots) ? d.shots : [];
      state.shots = shots.map((s) => {
        const files = s.files || {};
        const still = files.still || {};
        return {
          index: s.index,
          shot_type: s.shot_type || '',
          characters: s.characters || [],
          scene: s.scene || '',
          narration: s.narration || '',
          // path 是磁盘绝对路径，前端要转成 /media/ 的 URL
          still: still.path || '',
          hasStill: !!still.path,
          variants: still.variants || 0,
        };
      });
    }

    if (reviewRes.status === 'fulfilled' && reviewRes.value) {
      const items = (reviewRes.value.items || []);
      for (const it of items) {
        state.bad.add(Number(it.shot));
        if (it.reason) state.badReasons[Number(it.shot)] = it.reason;
      }
    }
  }

  function renderAll() {
    renderSummary();
    renderHealth();
    renderManual();
    renderConsistency();
    renderCluster();
    renderChars();
  }

  /* ---------------- 状态体检 ---------------- */

  async function loadHealth() {
    state.check = null;
    if (!state.name) return;
    try {
      state.check = await StateCheck.chapter(state.name, state.chapter);
    } catch (e) {
      state.check = { error: e.message };
    }
  }

  /**
   * 状态体检：state.json 的记录和磁盘实际文件是否一致。
   *
   * 为什么值得单独放一块：
   *   2026-11-27 出过真实事故 —— 这一集的 state.json 停在 11-20 的旧版（41 项），
   *   而 11-26 真实跑完写的是 114 项，22 个配音项在记录里查不到。
   *   数据文件都在，但下次重跑会以为「没做过」而重复生成，白花钱。
   *   自动备份只能回滚，看不出来「这份是旧的」，所以要主动体检。
   */
  function renderHealth() {
    const c = state.check;
    if (!state.name) {
      mount(healthBox, [el('h2', {}, '状态体检'),
        el('p', { class: 'muted' }, '先选项目和集数')]);
      return;
    }
    if (!c) {
      mount(healthBox, [el('h2', {}, '状态体检'),
        el('p', { class: 'muted' }, '读取中…')]);
      return;
    }
    if (c.error) {
      mount(healthBox, [el('h2', {}, '状态体检'),
        el('p', { style: { color: 'var(--err)' } }, '体检失败：' + c.error)]);
      return;
    }

    const s = c.summary || {};
    const issues = c.issues || [];
    const errs = issues.filter((x) => x.level === 'ERROR');
    const warns = issues.filter((x) => x.level === 'WARN');
    const infos = issues.filter((x) => x.level === 'INFO');

    // 顶部结论
    let verdict;
    let color;
    if (errs.length) {
      verdict = '有问题：' + errs.length + ' 个错误';
      color = 'var(--err)';
    } else if (warns.length) {
      verdict = '基本正常：' + warns.length + ' 个提醒';
      color = 'var(--warn)';
    } else {
      verdict = '记录和磁盘一致';
      color = 'var(--accent)';
    }

    const colorOf = (lv) => (lv === 'ERROR' ? 'var(--err)'
      : lv === 'WARN' ? 'var(--warn)' : 'var(--dim)');

    const list = issues.length
      ? el('div', { style: { marginTop: '10px' } }, issues.map((it) => el('div', {
        style: { padding: '8px 10px', marginBottom: '6px',
                 borderRadius: '5px', background: 'var(--panel2)',
                 borderLeft: '3px solid ' + colorOf(it.level) },
      }, [
        el('div', { style: { fontWeight: '600', fontSize: '13px',
                             color: colorOf(it.level) } },
          '[' + it.level + '] ' + it.msg),
        it.detail
          ? el('div', { style: { fontSize: '11px', color: 'var(--dim)',
                                 marginTop: '3px', wordBreak: 'break-all' } },
            it.detail)
          : null,
      ])))
      : el('p', { style: { color: 'var(--accent)' } },
        '没有发现问题：记录里的每一项都能在磁盘上找到对应文件。');

    mount(healthBox, [
      el('h2', {}, '状态体检'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '核对 state.json 的记录和磁盘实际文件。记录落后会导致重跑时'
        + '重复生成已经做过的镜，白花钱 —— 出图一项 ¥0.20，视频一项 ¥4。'),
      el('div', {
        style: { display: 'grid', gap: '12px', marginTop: '10px',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(140px,1fr))' },
      }, [
        kv('结论', verdict, color),
        kv('记录项数', String(s.items ?? '—')),
        kv('错误 / 提醒 / 提示',
          (s.errors ?? 0) + ' / ' + (s.warns ?? 0) + ' / ' + (s.infos ?? 0)),
        kv('记录时间', (s.state_updated_at || '—').replace('T', ' ')),
        kv('磁盘最新', (s.disk_newest || '—').replace('T', ' ')),
        kv('落后', s.lag_days === null || s.lag_days === undefined
          ? '—' : (s.lag_days.toFixed(1) + ' 天'),
        (s.lag_days !== null && s.lag_days > 1) ? 'var(--warn)' : 'inherit'),
      ]),
      list,
      errs.length || warns.length
        ? el('p', { class: 'muted', style: { fontSize: '11px', marginTop: '8px' } },
          '说明：错误=记录说做完了但文件不在；提醒=磁盘上有文件但没记进 state'
          + '（重跑会重复花钱），或记录时间明显早于磁盘。')
        : null,
    ]);
  }

  /* ---------------- 人工过图 ---------------- */

  /**
   * 逐镜缩略图 + 点一下标废图。
   *
   * 交互设计取舍：
   *   · 用缩略图网格而不是表格 —— 判断画面好坏必须看图，表格里只看数字没用
   *   · 单击就切换标记，不做二次确认 —— 过图是高频动作，
   *     每次弹确认框会让人放弃使用；标错了再点一下就能取消
   *   · 备注用 title（悬停提示）不弹输入框，避免打断过图节奏。
   *     想要备注可以在浏览器里点开大图后自己记，或者后续再加
   */
  function renderManual() {
    if (!state.name) {
      mount(manualBox, [
        el('h2', {}, '人工过图'),
        el('p', { class: 'muted' }, '先选项目'),
      ]);
      return;
    }

    const all = state.shots;
    const badCount = all.filter((s) => state.bad.has(s.index)).length;
    const list = state.onlyBad ? all.filter((s) => state.bad.has(s.index)) : all;

    const head = el('div', {
      style: { display: 'flex', alignItems: 'center', gap: '12px',
               flexWrap: 'wrap', marginBottom: '10px' },
    }, [
      el('h2', { style: { margin: '0' } },
        '人工过图（' + all.length + ' 镜，标记 ' + badCount + ' 张）'),
      el('button', {
        class: state.onlyBad ? '' : 'ghost',
        onclick: () => { state.onlyBad = !state.onlyBad; renderManual(); },
      }, state.onlyBad ? '看全部' : '只看废图'),
      el('button', {
        class: 'ghost',
        onclick: clearMarks,
      }, '清空标记'),
      el('button', {
        onclick: retryBad,
      }, '重跑废图' + (badCount ? '（' + badCount + '）' : '')),
    ]);

    const hint = el('p', { class: 'muted', style: { fontSize: '12px' } },
      '点图标记/取消。自动检查抓不到「双脸、涂抹块、发色漂移」这类问题，'
      + '这些只能人眼看。标完后重跑任务只会补被标的镜，不用整集重来。');

    if (!list.length) {
      mount(manualBox, [
        head, hint,
        el('p', { class: 'muted' },
          all.length ? '没有废图标记。' : '这一集还没有出图。'),
      ]);
      return;
    }

    const grid = el('div', {
      style: { display: 'grid', gap: '10px', marginTop: '10px',
               gridTemplateColumns: 'repeat(auto-fill,minmax(150px,1fr))' },
    }, list.map(thumbCell));

    mount(manualBox, [head, hint, grid]);
  }

  function thumbCell(s) {
    const isBad = state.bad.has(s.index);
    const reason = state.badReasons[s.index] || '';

    // 缩略图走 /thumb（后端已按尺寸缓存），否则 40 张原图会拖死页面
    const img = s.hasStill
      ? el('img', {
        src: '/thumb/' + encodeURIComponent(s.still),
        alt: '镜' + s.index,
        loading: 'lazy',
        style: { width: '100%', display: 'block',
                 borderRadius: '4px', aspectRatio: '3/4',
                 objectFit: 'cover' },
      })
      : el('div', {
        style: { width: '100%', aspectRatio: '3/4', display: 'grid',
                 placeItems: 'center', background: 'var(--panel2)',
                 borderRadius: '4px', color: 'var(--dim)',
                 fontSize: '12px' },
      }, '无图');

    const cell = el('div', {
      title: reason ? ('备注：' + reason) : (s.scene || ''),
      onclick: () => toggleShot(s.index),
      style: {
        cursor: 'pointer',
        padding: '6px',
        borderRadius: '6px',
        // 废图用红框 + 降透明度，一眼能扫出来
        border: isBad ? '2px solid var(--err)' : '2px solid transparent',
        opacity: isBad ? '0.55' : '1',
        background: isBad ? 'rgba(220,60,60,.08)' : 'transparent',
        transition: 'all .12s',
      },
    }, [
      img,
      el('div', {
        style: { fontSize: '11px', marginTop: '4px',
                 display: 'flex', justifyContent: 'space-between',
                 gap: '4px' },
      }, [
        el('span', {}, '镜' + String(s.index).padStart(2, '0')
          + (s.shot_type ? ' · ' + s.shot_type : '')),
        el('span', { style: { color: isBad ? 'var(--err)' : 'var(--dim)' } },
          isBad ? '废' : ''),
      ]),
    ]);

    return cell;
  }

  async function toggleShot(shot) {
    const wasBad = state.bad.has(shot);
    // 先本地改，让点击立刻有反馈；失败再回滚
    if (wasBad) state.bad.delete(shot); else state.bad.add(shot);
    renderManual();

    try {
      const r = await Review.toggle(state.name, state.chapter, shot,
        { reason: wasBad ? '' : '人工标记' });
      if (r && Array.isArray(r.items)) {
        state.bad = new Set(r.items.map((x) => Number(x.shot)));
        state.badReasons = {};
        for (const it of r.items) {
          if (it.reason) state.badReasons[Number(it.shot)] = it.reason;
        }
      }
      renderManual();
    } catch (e) {
      // 回滚
      if (wasBad) state.bad.add(shot); else state.bad.delete(shot);
      renderManual();
      toast('标记失败：' + e.message);
    }
  }

  /**
   * 把标成废图的镜重跑一遍。
   *
   * 为什么要有这一步：
   *   标了不重跑等于没标。而整集重跑（40 镜）要几十块，
   *   只重跑被标的 3~5 镜花不到 1 块，这才是标记的价值。
   *
   * only_bad: true 是关键 —— 不加的话会把「失败的/降级的」也一起重跑，
   * 可能白花一笔钱。这里只针对人工标的废图。
   */
  async function retryBad() {
    const n = state.bad.size;
    if (!n) {
      toast('还没有标记废图');
      return;
    }
    if (!confirm('重跑 ' + n + ' 个被标记的镜？\n'
      + '只重跑这几镜，不会动其他镜头。')) {
      return;
    }
    try {
      const r = await Projects.retry(state.name, state.chapter, { only_bad: true });
      toast('已提交重跑：' + ((r && r.reset_bad) || 0) + ' 镜');
      state.bad = new Set();
      state.badReasons = {};
      renderManual();
    } catch (e) {
      toast('重跑失败：' + e.message);
    }
  }

  async function clearMarks() {
    const n = state.bad.size;
    if (!n) {
      toast('还没有标记');
      return;
    }
    // 把数量提前存下来：清空后 state.bad.size 就是 0 了，
    // 直接拼进提示会显示「已清空 0 个」
    try {
      await Review.clear(state.name, state.chapter);
      state.bad = new Set();
      state.badReasons = {};
      renderManual();
      toast('已清空 ' + n + ' 个标记');
    } catch (e) {
      toast('清空失败：' + e.message);
    }
  }

  /* ---------------- 概览 ---------------- */

  function renderSummary() {
    const d = state.data;
    if (!d) {
      mount(summaryBox, [
        el('h2', {}, '审核结果'),
        el('p', { class: 'muted' },
          '这个项目/集还没有审核结果。跑完一集出图后会自动生成报告。'),
      ]);
      return;
    }

    const c = (d.consistency || {}).stats || {};
    const cl = d.cluster || {};
    const chars = d.characters || [];

    const ok = c.OK || 0;
    const warn = c.WARN || 0;
    const fail = c.FAIL || 0;
    const total = ok + warn + fail;

    mount(summaryBox, [
      el('h2', {}, '审核结果 · ' + d.project + ' 第 ' + d.chapter + ' 集'),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))',
                 gap: '14px', marginTop: '10px' },
      }, [
        kv('一致性巡检', total ? (ok + '/' + total) : '无数据',
          fail ? 'var(--err)' : 'var(--accent)'),
        kv('巡检异常', String(fail), fail ? 'var(--err)' : 'inherit'),
        kv('聚类离群', String(cl.total_outliers ?? 0),
          cl.total_outliers ? 'var(--warn)' : 'inherit'),
        kv('角色', String(chars.length)),
        kv('有三视图', String(chars.filter((x) => (x.views || []).length)
          .length)),
      ]),
    ]);
  }

  /* ---------------- 一致性巡检 ---------------- */

  function renderConsistency() {
    const d = state.data;
    const rep = d && d.consistency;
    if (!rep) {
      mount(consistBox, [
        el('h2', {}, '一致性巡检'),
        el('p', { class: 'muted' }, '没有 consistency_report.json'),
      ]);
      return;
    }

    const shots = rep.shots || [];
    // 有问题的排前面
    const sorted = [...shots].sort((a, b) => {
      const w = { FAIL: 0, WARN: 1, OK: 2 };
      return (w[a.level] ?? 9) - (w[b.level] ?? 9);
    });

    const rows = sorted.map((s) => ({
      shot: s.shot_id || '',
      level: s.level || '',
      median: fmt4(s.scores && s.scores.median),
      worst: fmt4(s.scores && s.scores.worst),
      note: (s.notes || []).join('；'),
      _lv: s.level,
    }));

    const tbl = table([
      { key: 'shot', label: '镜头' },
      { key: 'level', label: '结论' },
      { key: 'median', label: '中位相似度' },
      { key: 'worst', label: '最差' },
      { key: 'note', label: '说明' },
    ], rows, '没有巡检数据');

    // 给结论列上色
    tbl.querySelectorAll('tbody tr').forEach((tr, i) => {
      const lv = rows[i] && rows[i]._lv;
      const td = tr.children[1];
      if (!td) return;
      td.style.fontWeight = '600';
      td.style.color = lv === 'FAIL' ? 'var(--err)'
        : lv === 'WARN' ? 'var(--warn)' : 'var(--accent)';
    });

    mount(consistBox, [
      el('h2', {}, '一致性巡检（' + shots.length + ' 镜）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '每张图和「全体中位相似度」比。偏离太多的标 FAIL——'
        + '通常意味着这一镜的色调或结构和其他镜差得远。'),
      tbl,
    ]);
  }

  /* ---------------- 批内聚类 ---------------- */

  function renderCluster() {
    const d = state.data;
    const rep = d && d.cluster;
    if (!rep) {
      mount(clusterBox, [
        el('h2', {}, '批内聚类'),
        el('p', { class: 'muted' }, '没有 cluster_audit.json'),
      ]);
      return;
    }

    const chars = rep.characters || {};
    const names = Object.keys(chars);
    const rows = names.map((n) => {
      const r = chars[n] || {};
      const st = r.stats || {};
      const outs = r.outliers || [];
      return {
        name: n,
        n: st.n ?? '—',
        median: fmt4(st.median),
        mad: fmt4(st.mad),
        outliers: outs.length
          ? outs.map((o) => (o.label || '') + '(' + fmt4(o.avg_sim) + ')')
            .join('、')
          : (r.note || '无'),
        quality: r.group_quality === 'POOR' ? '不合格' : '正常',
        _poor: r.group_quality === 'POOR',
        _out: outs.length,
      };
    });

    const tbl = table([
      { key: 'name', label: '角色' },
      { key: 'n', label: '镜数' },
      { key: 'median', label: '中位数' },
      { key: 'mad', label: 'MAD' },
      { key: 'outliers', label: '疑似离群' },
      { key: 'quality', label: '整组质量' },
    ], rows, '没有聚类数据');

    tbl.querySelectorAll('tbody tr').forEach((tr, i) => {
      const rec = rows[i];
      if (!rec) return;
      const tdOut = tr.children[4];
      const tdQ = tr.children[5];
      if (tdOut) {
        tdOut.style.color = rec._out ? 'var(--warn)' : 'var(--dim)';
      }
      if (tdQ) {
        tdQ.style.fontWeight = '600';
        tdQ.style.color = rec._poor ? 'var(--err)' : 'var(--accent)';
      }
    });

    mount(clusterBox, [
      el('h2', {}, '批内聚类（' + names.length + ' 个角色）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '同一角色的所有镜头互相比，找「和同批都不像」的那几镜。'
        + '判据是中位数 + MAD，不是标准差——一组正常镜头的标准差太小会误报，'
        + '而真有离群时标准差又会被离群点自己拉大。'),
      tbl,
    ]);
  }

  /* ---------------- 三视图状态 ---------------- */

  function renderChars() {
    const d = state.data;
    const list = d && d.characters;
    if (!list || !list.length) {
      mount(charBox, [
        el('h2', {}, '角色三视图'),
        el('p', { class: 'muted' }, '没有找到角色目录'),
      ]);
      return;
    }

    const rows = list.map((c) => {
      const views = (c.views || []).join(' / ') || '无';
      return {
        name: c.name,
        dir: c.dir || '—',
        views: views,
        sheet: c.has_sheet ? '已拼' : '未拼',
        _v: (c.views || []).length,
        _s: !!c.has_sheet,
      };
    });

    const tbl = table([
      { key: 'name', label: '角色' },
      { key: 'dir', label: '目录' },
      { key: 'views', label: '三视图' },
      { key: 'sheet', label: '拼图' },
    ], rows, '没有角色');

    tbl.querySelectorAll('tbody tr').forEach((tr, i) => {
      const rec = rows[i];
      if (!rec) return;
      const tdV = tr.children[2];
      const tdS = tr.children[3];
      if (tdV) tdV.style.color = rec._v >= 2 ? 'var(--accent)' : 'var(--dim)';
      if (tdS) {
        tdS.style.fontWeight = '600';
        tdS.style.color = rec._s ? 'var(--accent)' : 'var(--dim)';
      }
    });

    const ready = rows.filter((r) => r._s).length;

    mount(charBox, [
      el('h2', {}, '角色三视图（' + ready + '/' + rows.length + ' 已拼）'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '有正面/侧面/背面时拼成一张横排图当参考，信息量翻三倍但只占一个名额。'
        + '实测一致度：单张约 70%，严格三视图约 85%。'
        + '前提是三张必须同服装、同姿势、同背景，仅角度不同。'),
      tbl,
    ]);
  }
}

/* ---------------- 小工具 ---------------- */

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '16px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}

function fmt4(v) {
  if (v === null || v === undefined || isNaN(v)) return '—';
  return Number(v).toFixed(4);
}
