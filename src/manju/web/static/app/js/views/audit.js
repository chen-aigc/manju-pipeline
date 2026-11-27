/**
 * 审核页：一集的三种质量检查结果。
 *
 * 三块内容来自不同机制，放在一起看才有意义：
 *   1. 一致性巡检  —— 每张图和「群体的中位数」比，找出整体偏离的镜
 *   2. 批内聚类    —— 同一角色的镜互相比，找出「和同批角色都不像」的
 *   3. 三视图状态  —— 哪些角色有正面/侧/背，能不能拼图
 *
 * 为什么放在一页：
 *   三者互为补充。巡检看整体色调/结构，聚类看角色身份，三视图看源头素材。
 *   分散在三个页面会让人忘了它们其实是同一件事的三个角度。
 */
import { Audit, Projects } from '../api.js';
import { el, mount, table, toast } from '../utils.js';

const STORE_KEY = 'manju_audit_target';

// 渲染 审核页：一集的三种质量检查结果
export async function render(view) {
  const state = {
    projects: [],
    name: '',
    chapter: 1,
    data: null,
  };

  // ---- 顶部选择器 ----
  const bar = el('div', { class: 'panel' });
  const summaryBox = el('div', { class: 'panel' });
  const consistBox = el('div', { class: 'panel' });
  const clusterBox = el('div', { class: 'panel' });
  const charBox = el('div', { class: 'panel' });

  mount(view, [bar, summaryBox, consistBox, clusterBox, charBox]);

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
    renderAll();
  }

  function renderAll() {
    renderSummary();
    renderConsistency();
    renderCluster();
    renderChars();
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
