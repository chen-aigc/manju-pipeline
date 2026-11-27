/**
 * 监控页：实时看服务状态、GPU、成本、告警、磁盘占用。
 *
 * 和旧前端的区别：
 *   旧版把轮询定时器挂在全局，切页不停，后台一直请求。
 *   这里把 timer 放在 state 里，由 router 在离场时调用清理函数。
 *
 * 另外旧版有个「开始轮询」按钮 + 「自动刷新」勾选，两者语义重叠
 * （按钮点了开始，勾选又控制自动）——用户容易困惑。
 * 新版只有一个开关：开着就按间隔刷，关了就停。
 */
import { Health, Gpu, Spend, Alerts, Resources } from '../api.js';
import { el, mount, table, fmtTime } from '../utils.js';

const INTERVALS = [
  { v: 1000, label: '1 秒' },
  { v: 2000, label: '2 秒' },
  { v: 5000, label: '5 秒' },
  { v: 10000, label: '10 秒' },
];

// 渲染 监控页：实时看服务状态、GPU、成本、告警、磁盘占用
export async function render(view) {
  const state = {
    on: true,
    interval: 2000,
    timer: null,
    stop: false,
    lastAt: '',
    data: {},
  };

  // ---- 骨架 ----
  const barPanel = el('div', { class: 'panel' });
  const alertBox = el('div', { class: 'panel', style: { display: 'none' } });
  const statsBox = el('div', { class: 'panel' });
  const gpuBox = el('div', { class: 'panel' });
  const spendBox = el('div', { class: 'panel' });
  const alertsBox = el('div', { class: 'panel' });
  const resBox = el('div', { class: 'panel' });

  mount(view, [
    barPanel,
    alertBox,
    statsBox,
    el('div', { class: 'flex2' }, [
      el('div', { class: 'col' }, [gpuBox]),
      el('div', { class: 'col' }, [spendBox]),
    ]),
    alertsBox,
    resBox,
  ]);

  renderBar();
  await refresh();

  /* ---------------- 顶部控制 ---------------- */

  function renderBar() {
    const sel = el('select', {
      style: { width: '110px' },
      onchange: (e) => {
        state.interval = Number(e.target.value);
        restartTimer();
      },
    }, INTERVALS.map((o) => {
      const op = el('option', { value: String(o.v) }, o.label);
      if (o.v === state.interval) op.selected = true;
      return op;
    }));

    const sw = el('input', { type: 'checkbox' });
    sw.checked = state.on;
    sw.addEventListener('change', () => {
      state.on = sw.checked;
      if (state.on) { refresh(); restartTimer(); }
      else if (state.timer) { clearInterval(state.timer); state.timer = null; }
    });

    mount(barPanel, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '12px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '实时监控'),
        el('label', {
          style: { display: 'flex', alignItems: 'center', gap: '6px',
                   fontSize: '13px' },
        }, [sw, el('span', {}, '自动刷新')]),
        el('span', { class: 'muted' }, '间隔'),
        sel,
        el('button', {
          class: 'ghost',
          onclick: () => refresh(),
        }, '立即刷新'),
        el('span', {
          class: 'muted',
          id: 'monLast',
          style: { marginLeft: 'auto', fontSize: '12px' },
        }, ''),
      ]),
    ]);
  }

  function setLastAt() {
    const n = document.querySelector('#monLast');
    if (n) n.textContent = '最后更新 ' + state.lastAt;
  }

  /* ---------------- 拉数据 ---------------- */

  async function refresh() {
    const [h, g, s, a, r] = await Promise.allSettled([
      Health.status(), Gpu.status(), Spend.summary(),
      Alerts.list(), Resources.list(),
    ]);
    state.data = {
      health: val(h), gpu: val(g), spend: val(s),
      alerts: val(a), resources: val(r),
    };
    state.lastAt = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    setLastAt();
    renderAll();
  }

  function renderAll() {
    renderAlert();
    renderStats();
    renderGpu();
    renderSpend();
    renderAlerts();
    renderResources();
  }

  /* ---------------- 各区块 ---------------- */

  /** 顶部红色告警条：磁盘超限这种必须第一眼看到 */
  function renderAlert() {
    const h = state.data.health || {};
    const disk = h.disk || {};
    const msgs = [];

    if (disk.over_limit) {
      msgs.push('磁盘超限：projects 目录 ' + (disk.projects_mb || 0).toFixed(0)
        + ' MB，超过上限 ' + (disk.limit_mb || 0) + ' MB');
    }
    if (h.ok === false) {
      msgs.push('服务状态异常');
    }

    if (!msgs.length) {
      alertBox.style.display = 'none';
      return;
    }
    alertBox.style.display = '';
    alertBox.style.background = 'rgba(220,38,38,.08)';
    alertBox.style.borderColor = 'var(--err)';
    mount(alertBox, msgs.map((m) => el('p', {
      style: { color: 'var(--err)', fontWeight: '600', margin: '4px 0' },
    }, '⚠ ' + m)));
  }

  function renderStats() {
    const h = state.data.health || {};
    const disk = h.disk || {};
    const provs = h.providers || {};

    const items = [
      kv('服务', h.ok ? '正常' : '异常',
        h.ok ? 'var(--accent)' : 'var(--err)'),
      kv('运行中', String(h.running ?? 0)),
      kv('任务数', String(h.jobs ?? 0)),
      kv('能力类别', Object.keys(provs).length + ' 类'),
      kv('磁盘剩余', (disk.free_gb ?? '—') + ' GB'),
      kv('projects', (disk.projects_mb ?? 0).toFixed(0) + ' MB',
        disk.over_limit ? 'var(--err)' : 'inherit'),
    ];

    mount(statsBox, [
      el('h2', {}, '状态'),
      el('div', { style: { display: 'grid',
                           gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))',
                           gap: '14px' } }, items),
    ]);
  }

  function renderGpu() {
    const g = state.data.gpu || {};
    if (!g.available) {
      mount(gpuBox, [
        el('h2', {}, 'GPU'),
        el('p', { class: 'muted' }, '没有检测到 GPU 或 nvidia-smi 不可用'),
      ]);
      return;
    }

    const list = g.gpus || [];
    const children = [el('h2', {}, 'GPU（' + list.length + '）')];

    list.forEach((gpu) => {
      children.push(el('div', {
        style: { padding: '10px 0', borderTop: '1px solid var(--line)' },
      }, [
        el('div', {
          style: { display: 'flex', justifyContent: 'space-between',
                   alignItems: 'baseline', gap: '8px' },
        }, [
          el('strong', { style: { fontSize: '13px' } }, gpu.name),
          el('span', {
            style: { fontSize: '12px', color: 'var(--dim)' },
          }, gpu.temp_c + '°C'),
        ]),
        el('div', {
          style: { display: 'flex', gap: '16px', marginTop: '6px',
                   fontSize: '12px', color: 'var(--dim)' },
        }, [
          el('span', {}, '显存 ' + gpu.mem_used_mb + ' / ' + gpu.mem_total_mb + ' MB'),
          el('span', {}, '占用 ' + gpu.mem_pct + '%'),
          el('span', {}, '载荷 ' + gpu.util_pct + '%'),
          el('span', {}, (gpu.power_w || 0).toFixed(1) + ' W'),
        ]),
        progressBar(gpu.mem_pct, gpu.mem_pct > 85 ? 'var(--err)' : 'var(--blue)'),
      ]));
    });

    mount(gpuBox, children);
  }

  function renderSpend() {
    const s = state.data.spend || {};
    const daily = s.daily || {};
    const days = daily.days || [];

    const children = [
      el('h2', {}, '成本'),
      el('div', {
        style: { display: 'flex', alignItems: 'baseline', gap: '10px' },
      }, [
        el('span', {
          style: { fontSize: '22px', fontWeight: '600',
                   color: 'var(--accent)' },
        }, '¥' + (daily.today ?? 0).toFixed(2)),
        el('span', { class: 'muted' }, '今日 ｜ 累计 ¥'
          + (daily.total ?? 0).toFixed(2)),
      ]),
    ];

    if (days.length) {
      children.push(table([
        { key: 'date', label: '日期' },
        { key: 'amount', label: '金额（元）',
          fmt: (v) => '¥' + Number(v || 0).toFixed(4) },
      ], days.slice(0, 7)));
    }

    mount(spendBox, children);
  }

  function renderAlerts() {
    const a = state.data.alerts || {};
    const active = a.alerts || [];
    const hist = (a.history || []).slice(0, 10);

    const children = [el('h2', {}, '告警（当前 ' + active.length + ' 条）')];

    if (!active.length) {
      children.push(el('p', { class: 'muted' }, '当前没有未处理的告警'));
    } else {
      children.push(table([
        { key: 'level', label: '级别', fmt: (v) => levelText(v) },
        { key: 'message', label: '内容' },
        { key: 'count', label: '次数' },
        { key: 'ts', label: '时间', fmt: fmtTime },
      ], active));
    }

    if (hist.length) {
      children.push(el('details', { style: { marginTop: '12px' } }, [
        el('summary', {
          class: 'muted', style: { cursor: 'pointer', fontSize: '13px' },
        }, '历史（最近 ' + hist.length + ' 条）'),
        table([
          { key: 'level', label: '级别', fmt: (v) => levelText(v) },
          { key: 'message', label: '内容' },
          { key: 'ts', label: '时间', fmt: fmtTime },
        ], hist),
      ]));
    }

    mount(alertsBox, children);
  }

  function renderResources() {
    const r = state.data.resources || {};
    const entries = r.entries || [];
    const totalMb = entries.reduce((s, e) => s + (e.size_mb || 0), 0);

    const children = [
      el('h2', {}, '磁盘占用建议（' + entries.length + ' 项，共 '
        + totalMb.toFixed(0) + ' MB）'),
    ];

    if (!entries.length) {
      children.push(el('p', { class: 'muted' }, '没有可清理的内容'));
    } else {
      children.push(table([
        { key: 'kind', label: '类型', fmt: kindText },
        { key: 'path', label: '路径',
          fmt: (v) => {
            const s = String(v || '');
            return s.length > 60 ? '…' + s.slice(-58) : s;
          } },
        { key: 'size_mb', label: '大小（MB）',
          fmt: (v) => (v >= 1 ? Number(v).toFixed(0) : '<1') },
        { key: 'reason', label: '原因' },
      ], entries.slice(0, 20)));
    }

    mount(resBox, children);
  }

  /* ---------------- 定时器 ---------------- */

  function restartTimer() {
    if (state.timer) {
      clearInterval(state.timer);
      state.timer = null;
    }
    if (!state.on) return;
    state.timer = setInterval(() => {
      if (state.stop || !state.on) return;
      refresh();
    }, state.interval);
  }
  restartTimer();

  // 离开本页时停掉，别让它在后台继续打接口
  return () => {
    state.stop = true;
    if (state.timer) clearInterval(state.timer);
  };
}

/* ---------------- 小工具 ---------------- */

function val(r) {
  return r.status === 'fulfilled' ? r.value : null;
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '15px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}

function progressBar(pct, color) {
  const outer = el('div', {
    style: { height: '6px', background: 'var(--panel2)',
             borderRadius: '999px', overflow: 'hidden', marginTop: '8px' },
  });
  outer.appendChild(el('div', {
    style: {
      height: '100%', width: Math.max(0, Math.min(100, pct)) + '%',
      background: color || 'var(--accent)',
    },
  }));
  return outer;
}

function levelText(v) {
  const m = { info: '信息', warn: '警告', error: '错误', critical: '严重' };
  return m[v] || String(v || '—');
}

function kindText(v) {
  const m = {
    large_project: '大项目',
    log: '日志',
    cache: '缓存',
    trash: '回收站',
    temp: '临时文件',
  };
  return m[v] || String(v || '—');
}
