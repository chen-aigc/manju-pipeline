/**
 * 任务页：看当前任务的进度、阶段、成本、事件，以及队列。
 *
 * 这个页面是重构里最复杂的一页，难点在三个地方：
 *   1. 数据来源多：jobs 列表、任务详情、队列，各自独立接口
 *   2. 要能切换任务：点最近任务列表切到那个任务的详情
 *   3. 要能轮询：任务在跑的时候每 2 秒刷新一次，离场必须停掉
 *
 * 旧前端把这三件事揉在一个 initJobs() 里，轮询定时器还挂在全局，
 * 切到别的页面时不停，导致后台一直发请求。这里用 render 的返回值
 * 做清理函数，router 会在切页时调用。
 */
import { Jobs, Logs, Projects } from '../api.js';
import { el, mount, table, fmtTime, toast } from '../utils.js';

const POLL_MS = 2500;

// 渲染 任务页：看当前任务的进度、阶段、成本、事件，以及队列
export async function render(view) {
  const state = {
    jobs: [],
    current: null,     // 当前查看的任务详情
    queue: null,
    timer: null,
    stop: false,
    submitting: false, // 防连点：提交中不再接受第二次点击
    projects: [],      // 已有项目名（给 datalist 用）
    // 表单值放在 state 里，这样轮询重绘时不会把用户输入清掉
    form: {
      project: '',
      chapter: 1,
      count: 1,
      target_shots: 40,
      topic: '',
      dry_run: false,   // 空跑：用 mock 插件，不调任何付费接口
    },
  };

  // ---- 布局骨架 ----
  const createPanel = el('div', { class: 'panel' });
  const headPanel = el('div', { class: 'panel' });
  const stagePanel = el('div', { class: 'panel' });
  const costPanel = el('div', { class: 'panel' });
  const eventPanel = el('div', { class: 'panel' });
  const queuePanel = el('div', { class: 'panel' });
  const listPanel = el('div', { class: 'panel' });

  mount(view, [
    createPanel,
    headPanel, stagePanel,
    el('div', { class: 'flex2' }, [
      el('div', { class: 'col' }, [costPanel]),
      el('div', { class: 'col' }, [queuePanel]),
    ]),
    eventPanel,
    listPanel,
  ]);

  // ---- 首次加载 ----
  try {
    const ps = await Projects.list();
    state.projects = Array.isArray(ps)
      ? ps.map((p) => (typeof p === 'string' ? p : (p && p.name) || ''))
        .filter(Boolean)
      : [];
  } catch (e) { /* 取不到项目列表不影响创建（可以手输新项目名） */ }

  await refreshAll();

  async function refreshAll() {
    try {
      const [jobsRes, queueRes] = await Promise.allSettled([
        Jobs.list(50), Jobs.queue(),
      ]);
      state.jobs = pickArray(jobsRes);
      state.queue = queueRes.status === 'fulfilled' ? queueRes.value : null;

      // 没指定当前任务就取最新的
      if (!state.current && state.jobs.length) {
        await selectJob(state.jobs[0].id);
        return;
      }
      if (state.current) {
        await selectJob(state.current.id, true);
      } else {
        renderAll();
      }
    } catch (e) {
      toast('加载失败：' + e.message);
    }
  }

  async function selectJob(id, silent) {
    try {
      state.current = await Jobs.detail(id);
      if (state.current && state.current.chapter && state.current.project) {
        // 顺手拿一份该集的日志，用于「实时日志」区块
        try {
          const lg = await Logs.chapter(
            state.current.project, state.current.chapter, 120);
          state.current._logs = (lg && lg.events) || [];
        } catch (e) {
          state.current._logs = [];
        }
      }
    } catch (e) {
      if (!silent) toast('取任务详情失败：' + e.message);
    }
    renderAll();
  }

  // ---- 渲染 ----
  function renderAll() {
    renderCreate();
    renderHead();
    renderStages();
    renderCost();
    renderEvents();
    renderQueue();
    renderList();
  }

  // ---- 新建任务 ----
  //
  // 这段是从旧前端补回来的。拆分时只搬了「看任务」，「建任务」漏了，
  // 导致新前端根本没法创建任务（api.js 里 Jobs.submit 一直没人调）。
  function renderCreate() {
    const f = state.form;

    const proj = el('input', {
      type: 'text',
      list: 'job-project-list',
      placeholder: '选已有的，或输入新项目名',
      value: f.project,
      style: { width: '220px' },
      oninput: (e) => { f.project = e.target.value; },
    });
    const datalist = el('datalist', { id: 'job-project-list' },
      state.projects.map((p) => el('option', { value: p })));

    const chapter = el('input', {
      type: 'number', min: '1', max: '999', value: String(f.chapter),
      style: { width: '80px' },
      oninput: (e) => { f.chapter = Math.max(1, Number(e.target.value) || 1); },
    });
    const count = el('input', {
      type: 'number', min: '1', max: '30', value: String(f.count),
      style: { width: '70px' },
      oninput: (e) => {
        f.count = Math.max(1, Math.min(30, Number(e.target.value) || 1));
      },
    });
    const shots = el('input', {
      type: 'number', min: '1', max: '200', value: String(f.target_shots),
      style: { width: '80px' },
      oninput: (e) => {
        f.target_shots = Math.max(1, Math.min(200, Number(e.target.value) || 40));
      },
    });
    const topic = el('textarea', {
      placeholder: '这一集的剧情：谁在什么地方做了什么，想要什么结果（留空则由 AI 生成）',
      rows: '2',
      style: { width: '100%', boxSizing: 'border-box', resize: 'vertical' },
      oninput: (e) => { f.topic = e.target.value; },
    }, f.topic);

    // 空跑开关：勾上就用 mock 插件，全程零 API 调用
    const dry = el('input', {
      type: 'checkbox',
      checked: f.dry_run,
      // 全局样式里 input { width: 100% }，复选框也会被撑满整行，
      // 把后面的文字挤到最右边。这里显式改回自动宽度。
      style: { width: 'auto', margin: 0, flex: '0 0 auto' },
      onchange: (e) => { f.dry_run = !!e.target.checked; },
    });
    const dryLabel = el('label', {
      style: {
        display: 'inline-flex', gap: '6px', alignItems: 'center',
        width: 'fit-content',           // 不撑满整行
        fontSize: '13px', color: 'var(--text)',
        userSelect: 'none', cursor: 'pointer', marginBottom: 0,
      },
    }, [dry, '空跑测试（用假数据跑一遍流程，不花钱，产出不能看）']);

    // 成本粗估：只给出图的钱，视频和配音按实际用量另算
    const hint = el('span', { class: 'muted', style: { fontSize: '12px' } }, '');

    const btn = el('button', {
      class: 'btn primary',
      onclick: () => submitJob(btn, hint),
    }, '开始生成');

    function updateHint() {
      const n2 = Math.max(1, f.count | 0);
      const s2 = Math.max(1, f.target_shots | 0);
      hint.textContent = '预计 ' + (n2 * s2) + ' 个镜头'
        + (n2 > 1 ? '（连续 ' + n2 + ' 集）' : '');
    }
    updateHint();
    [chapter, count, shots].forEach((x) => x.addEventListener('input', updateHint));

    mount(createPanel, [
      el('h2', {}, '新建任务'),
      el('div', {
        style: {
          display: 'flex', gap: '12px', flexWrap: 'wrap',
          alignItems: 'center', marginBottom: '10px',
        },
      }, [
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['项目', proj, datalist]),
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['集数', chapter]),
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['连续', count, '集']),
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['镜头数', shots]),
      ]),
      topic,
      el('div', { style: { marginTop: '8px' } }, [dryLabel]),
      el('div', {
        style: {
          display: 'flex', gap: '12px', alignItems: 'center', marginTop: '10px',
        },
      }, [btn, hint]),
    ]);
  }

  async function submitJob(btn, hint) {
    // 防连点：第一次点就把标志立起来，后面的点击直接忽略。
    // 后端也有防重复（同项目同集会 409），但这一层让用户立刻看到「在提交」，
    // 不用等一个网络来回才发现重复。
    if (state.submitting) return;

    const f = state.form;
    const project = String(f.project || '').trim();
    if (!project) {
      toast('先填个项目名');
      return;
    }
    if (project.startsWith('_') || project.startsWith('.')) {
      toast('项目名不能以下划线或点开头（那是系统保留的）');
      return;
    }
    const count = Math.max(1, Math.min(30, f.count | 0));
    const startCh = Math.max(1, f.chapter | 0);

    if (count > 1) {
      const ok = confirm(
        '将连续生成《' + project + '》第 ' + startCh + ' 到 '
        + (startCh + count - 1) + ' 集，共 ' + count + ' 集。\n'
        + '按每集 ' + (f.target_shots | 0) + ' 个镜头估算，可能要跑很久。\n\n'
        + '确定开始吗？');
      if (!ok) return;
    }

    state.submitting = true;
    btn.disabled = true;
    const oldText = btn.textContent;
    btn.textContent = '提交中…';
    if (hint) hint.textContent = '正在提交…';

    try {
      const body = {
        project: project,
        chapter: startCh,
        count: count,
        target_shots: Math.max(1, Math.min(200, f.target_shots | 0)),
      };
      if (f.topic && f.topic.trim()) body.topic = f.topic.trim();

      // 空跑：全部换成 mock 系插件。视频用 null（跳过），
      // 背景音乐用 none（不加）—— 这样整个流程不会碰任何付费接口。
      if (f.dry_run) {
        body.providers = {
          script: 'mock',
          image: 'placeholder',
          video: 'null',
          tts: 'mock',
          bgm: 'none',
          edit: 'rhythm',
        };
      }

      const job = await Jobs.submit(body);
      toast('任务已提交：' + (job && job.id ? job.id : ''));
      // 刷新列表并切到新任务
      state.current = null;
      await refreshAll();
      if (job && job.id) await selectJob(job.id, true);
    } catch (e) {
      // 409 是「已经有任务在跑」，把后端的话原样给用户
      toast('提交失败：' + (e && e.message ? e.message : e), 6000);
    } finally {
      state.submitting = false;
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  function renderHead() {
    const j = state.current;
    if (!j) {
      mount(headPanel, [
        el('h2', {}, '任务进度'),
        el('p', { class: 'muted' }, '还没有任务。'),
      ]);
      return;
    }

    const p = j.progress || {};
    const total = p.total || 0;
    const done = p.done || 0;
    const pct = total ? Math.round(done / total * 100) : 0;

    const titleRow = el('div', {
      style: { display: 'flex', alignItems: 'center', gap: '12px',
               marginBottom: '6px', flexWrap: 'wrap' },
    }, [
      el('h2', { style: { margin: '0' } }, j.title || '任务'),
      chip(statusText(j.status), statusColor(j.status)),
      el('span', {
        class: 'muted',
        style: { marginLeft: 'auto', fontSize: '11px' },
      }, j.id || ''),
    ]);

    mount(headPanel, [
      titleRow,
      el('p', { class: 'muted' }, metaLine(j)),

      el('div', {
        style: { display: 'flex', alignItems: 'baseline',
                 gap: '10px', margin: '18px 0 8px' },
      }, [
        el('span', { style: { fontSize: '26px', fontWeight: '600' } },
          pct + '%'),
        el('span', { class: 'muted' }, done + ' / ' + total),
      ]),
      progressBar(pct),

      el('div', {
        style: { marginTop: '16px', display: 'flex',
                 gap: '10px', flexWrap: 'wrap' },
      }, [
        el('button', {
          class: 'ghost',
          onclick: () => doCancel(j),
          style: canCancel(j) ? {} : { opacity: '.4', pointerEvents: 'none' },
        }, '取消任务'),
        el('button', {
          class: 'ghost',
          onclick: () => refreshAll(),
        }, '刷新'),
      ]),
    ]);
  }

  function renderStages() {
    const j = state.current;
    if (!j) { mount(stagePanel, []); return; }

    const by = j.by_stage || {};
    const keys = Object.keys(by);
    const rows = keys.map((k) => {
      const s = by[k] || {};
      return {
        stage: stageText(k),
        done: s.done || 0,
        ok: s.ok || 0,
        degraded: s.degraded || 0,
        failed: s.failed || 0,
        elapsed: (j.stage_times || {})[k],
      };
    });

    mount(stagePanel, [
      el('h2', {}, '各阶段'),
      table([
        { key: 'stage', label: '阶段' },
        { key: 'done', label: '完成' },
        { key: 'ok', label: '正常' },
        { key: 'degraded', label: '降级',
          fmt: (v) => (v ? String(v) : '—') },
        { key: 'failed', label: '失败',
          fmt: (v) => (v ? String(v) : '—') },
        { key: 'elapsed', label: '耗时', fmt: (v) => (v ? v.toFixed(1) + 's' : '—') },
      ], rows, '没有阶段数据'),
    ]);
  }

  function renderCost() {
    const j = state.current;
    if (!j) { mount(costPanel, []); return; }

    // cost 的字段是给程序看的（known_si / total_max_yuan …），
    // 不能直接罗列给用户。这里按语义取几个数，再翻译成人话。
    const c = j.cost || {};
    const num = (v) => Number(v || 0);
    const known = num(c.known_yuan);
    const totalMax = num(c.total_max_yuan);
    const totalMin = num(c.total_min_yuan);
    const unknownN = num(c.unknown_count);

    const children = [el('h2', {}, '成本')];

    // 总额：确认花钱就用大字，没花钱就说清楚为什么是 0
    if (known > 0) {
      children.push(el('p', {
        style: {
          fontSize: '26px', fontWeight: '600',
          color: 'var(--accent)', margin: '2px 0 6px',
        },
      }, '¥' + known.toFixed(2)));
    } else {
      children.push(el('p', { class: 'muted' },
        '这一集没有花钱（本地操作或空跑测试）'));
    }

    // 只有真存在「算不出准确价格」的项时才提示区间
    if (unknownN > 0) {
      children.push(el('p', {
        class: 'muted', style: { fontSize: '13px', margin: '2px 0 6px' },
      }, '另有 ' + unknownN + ' 项没拿到准确价格，估算在 ¥'
        + totalMin.toFixed(2) + ' ~ ¥' + totalMax.toFixed(2) + ' 之间'));
    }

    // 按阶段：只列真的花了钱的阶段，全 0 就不显示（空跑时省得一屏 0）
    const stageRows = Object.entries(c.by_stage || {})
      .map(([k, v]) => ({ stage: stageText(k), yuan: num(v) }))
      .filter((r) => r.yuan > 0)
      .sort((a, b) => b.yuan - a.yuan);
    if (stageRows.length) {
      children.push(el('h3', {
        style: { fontSize: '14px', margin: '12px 0 6px' },
      }, '按阶段'));
      children.push(table([
        { key: 'stage', label: '阶段' },
        { key: 'yuan', label: '金额', fmt: (v) => '¥' + num(v).toFixed(2) },
      ], stageRows));
    }

    // 按引擎
    const provRows = Object.entries(c.by_provider || {})
      .map(([k, v]) => ({ provider: k, yuan: num(v) }))
      .filter((r) => r.yuan > 0)
      .sort((a, b) => b.yuan - a.yuan);
    if (provRows.length) {
      children.push(el('h3', {
        style: { fontSize: '14px', margin: '12px 0 6px' },
      }, '按引擎'));
      children.push(table([
        { key: 'provider', label: '引擎' },
        { key: 'yuan', label: '金额', fmt: (v) => '¥' + num(v).toFixed(2) },
      ], provRows));
    }

    mount(costPanel, children);
  }

  function renderEvents() {
    const j = state.current;
    if (!j) { mount(eventPanel, []); return; }

    const events = (j._logs && j._logs.length) ? j._logs : (j.events || []);
    const recent = events.slice(-60).reverse();

    const rows = recent.map((e) => ({
      ts: fmtTime(e.ts),
      stage: stageText(e.stage),
      shot: e.shot === null || e.shot === undefined ? '—' : ('#' + e.shot),
      provider: e.provider || '—',
      status: statusText(e.status),
      elapsed: e.elapsed ? Number(e.elapsed).toFixed(1) + 's' : '—',
      detail: e.detail || '',
    }));

    mount(eventPanel, [
      el('h2', {}, '事件（最近 ' + rows.length + ' 条）'),
      table([
        { key: 'ts', label: '时间' },
        { key: 'stage', label: '阶段' },
        { key: 'shot', label: '镜' },
        { key: 'provider', label: '供应商' },
        { key: 'status', label: '状态' },
        { key: 'elapsed', label: '耗时' },
        { key: 'detail', label: '说明' },
      ], rows, '没有事件记录'),
    ]);
  }

  function renderQueue() {
    const q = state.queue;
    const children = [el('h2', {}, '队列')];
    if (!q) {
      children.push(el('p', { class: 'muted' }, '取不到队列'));
      mount(queuePanel, children);
      return;
    }

    children.push(el('p', { class: 'muted' },
      '并发上限 ' + (q.max_concurrent || '?')
      + ' ｜ 运行 ' + (q.running_count || 0)
      + ' ｜ 排队 ' + (q.queued_count || 0)));

    const running = (q.running || []).map((t) => ({
      title: t.title || t.project,
      status: statusText(t.status),
      stage: stageText(t.stage),
    }));
    if (running.length) {
      children.push(el('h3', {
        style: { fontSize: '13px', margin: '12px 0 6px' },
      }, '运行中'));
      children.push(table([
        { key: 'title', label: '任务' },
        { key: 'stage', label: '阶段' },
        { key: 'status', label: '状态' },
      ], running));
    }
    mount(queuePanel, children);
  }

  function renderList() {
    const rows = state.jobs.map((t) => ({
      title: t.title || t.project,
      status: statusText(t.status),
      stage: stageText(t.stage),
      created: fmtTime(t.created_at),
      id: t.id,
      _id: t.id,
    }));

    const tbl = table([
      { key: 'title', label: '任务' },
      { key: 'stage', label: '阶段' },
      { key: 'status', label: '状态' },
      { key: 'created', label: '创建时间' },
    ], rows, '没有任务');

    // 点行切换
    const trs = tbl.querySelectorAll('tbody tr');
    trs.forEach((tr, i) => {
      const rec = rows[i];
      if (!rec) return;
      if (state.current && state.current.id === rec._id) {
        tr.style.background = 'var(--panel2)';
      }
      tr.style.cursor = 'pointer';
      tr.addEventListener('click', () => selectJob(rec._id));
    });

    mount(listPanel, [
      el('h2', {}, '最近任务（点行切换）'),
      tbl,
    ]);
  }

  async function doCancel(j) {
    if (!canCancel(j)) return;
    if (!confirm('确定取消这个任务？')) return;
    try {
      await Jobs.cancel(j.id);
      toast('已请求取消');
      await refreshAll();
    } catch (e) {
      toast('取消失败：' + e.message);
    }
  }

  // ---- 轮询 ----
  // 只有任务还在跑才轮询；结束了就不折腾了
  function shouldPoll() {
    const j = state.current;
    return j && (j.status === 'running' || j.status === 'queued');
  }

  state.timer = setInterval(() => {
    if (state.stop) return;
    if (shouldPoll()) refreshAll();
  }, POLL_MS);

  // router 会在离开本页时调用这个
  return () => {
    state.stop = true;
    if (state.timer) clearInterval(state.timer);
  };
}

/* ---------------- 小工具 ---------------- */

function pickArray(res) {
  if (res.status !== 'fulfilled') return [];
  const v = res.value;
  if (Array.isArray(v)) return v;
  if (v && Array.isArray(v.jobs)) return v.jobs;
  return [];
}

function canCancel(j) {
  return j && (j.status === 'running' || j.status === 'queued');
}

function metaLine(j) {
  const bits = [];
  if (j.project) {
    bits.push(j.project
      + (j.chapters && j.chapters.length > 1
        ? ' 第' + j.chapters.join(',') + '集'
        : ' 第' + (j.chapter || 1) + '集'));
  }
  if (j.error) bits.push('错误：' + j.error);
  if (j.elapsed) bits.push('耗时 ' + Number(j.elapsed).toFixed(1) + 's');
  return bits.join(' ｜ ') || '—';
}

function statusText(s) {
  const m = {
    done: '完成', failed: '失败', stale: '已中断', running: '运行中',
    queued: '排队中', pending: '等待中', cancelled: '已取消',
    paused: '已暂停', ok: '正常', degraded: '降级', skipped: '跳过',
  };
  return m[s] || String(s || '—');
}

function statusColor(s) {
  if (s === 'done' || s === 'ok') return 'var(--accent)';
  if (s === 'failed') return 'var(--err)';
  if (s === 'degraded' || s === 'stale') return 'var(--warn)';
  return 'var(--dim)';
}

function stageText(k) {
  const m = {
    script: '剧本', image: '出图', video: '视频', tts: '配音',
    bgm: '配乐', edit: '剪辑', report: '报告', audio: '音频',
  };
  return m[k] || String(k || '—');
}

function chip(text, color) {
  return el('span', {
    style: {
      display: 'inline-block', padding: '2px 10px', borderRadius: '999px',
      fontSize: '12px', border: '1px solid ' + (color || 'var(--line)'),
      color: color || 'var(--dim)',
    },
  }, text);
}

function progressBar(pct) {
  const outer = el('div', {
    style: {
      height: '10px', background: 'var(--panel2)',
      borderRadius: '999px', overflow: 'hidden',
    },
  });
  const inner = el('div', {
    style: {
      height: '100%', width: Math.max(0, Math.min(100, pct)) + '%',
      background: 'var(--accent)', transition: 'width .4s ease',
    },
  });
  outer.appendChild(inner);
  return outer;
}
