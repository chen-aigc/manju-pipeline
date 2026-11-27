/**
 * 总览：一进来的第一屏。
 *
 * 回答三个问题：
 *   1. 现在有什么（项目卡片 + 封面）
 *   2. 跑到哪了（统计数字 + 最近任务）
 *   3. 有没有要我处理的（告警、磁盘、待办）
 *
 * 为什么不像以前那样只堆表格：
 *   表格适合「找具体某一项」，不适合「扫一眼知道状态」。
 *   第一屏应该是一眼能看完的卡片，点进去才是明细。
 */
import {
  Health, Projects, Auth, Jobs, Stats, Spend, Alerts, Gpu,
} from '../api.js';
import { el, mount, fmtTime } from '../utils.js';

// 渲染 总览：一进来的第一屏
export async function render(view) {
  const state = { data: {} };

  const heroBox = el('div', { class: 'panel' });
  const alertBox = el('div', { class: 'panel', style: { display: 'none' } });
  const statBox = el('div', { class: 'panel' });
  const projBox = el('div', { class: 'panel' });
  const jobBox = el('div', { class: 'panel' });
  const sysBox = el('div', { class: 'panel' });

  mount(view, [heroBox, alertBox, statBox, projBox, jobBox, sysBox]);

  await load();

  async function load() {
    const results = await Promise.allSettled([
      Health.status(), Projects.list(), Auth.status(), Jobs.list(10),
      Stats.summary(), Spend.summary(), Alerts.list(), Gpu.status(),
    ]);
    const names = ['health', 'projects', 'auth', 'jobs',
      'stats', 'spend', 'alerts', 'gpu'];
    names.forEach((n, i) => {
      state.data[n] = results[i].status === 'fulfilled'
        ? results[i].value : null;
    });
    renderAll();
  }

  function renderAll() {
    renderHero();
    renderAlerts();
    renderStats();
    renderProjects();
    renderJobs();
    renderSystem();
  }

  /* ---------------- 顶部欢迎条 ---------------- */

  function renderHero() {
    const st = state.data.stats || {};
    const now = new Date();
    const h = now.getHours();
    const greet = h < 6 ? '凌晨好' : h < 12 ? '上午好'
      : h < 14 ? '中午好' : h < 18 ? '下午好' : '晚上好';

    mount(heroBox, [
      el('div', {
        style: { display: 'flex', alignItems: 'baseline', gap: '12px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0', fontSize: '20px' } }, greet),
        el('span', { class: 'muted' },
          '目前有 ' + (st.projects ?? 0) + ' 个项目、'
          + (st.chapters ?? 0) + ' 集内容'),
      ]),
      el('div', {
        style: { display: 'flex', gap: '8px', marginTop: '14px',
                 flexWrap: 'wrap' },
      }, [
        quickLink('看成片', 'chapter'),
        quickLink('跑任务', 'job'),
        quickLink('看审核', 'audit'),
        quickLink('看监控', 'monitor'),
      ]),
    ]);
  }

  function quickLink(label, path) {
    const b = el('button', { class: 'ghost' }, label);
    b.addEventListener('click', () => {
      location.hash = '#/' + path;
    });
    return b;
  }

  /* ---------------- 告警条 ---------------- */

  function renderAlerts() {
    const h = state.data.health || {};
    const disk = h.disk || {};
    const al = state.data.alerts || {};
    const active = al.alerts || [];

    const msgs = [];
    if (disk.over_limit) {
      msgs.push('磁盘超限：projects 已用 ' + (disk.projects_mb || 0).toFixed(0)
        + ' MB，上限 ' + (disk.limit_mb || 0) + ' MB');
    }
    active.forEach((a) => {
      msgs.push((a.message || '') + (a.count > 1 ? '（×' + a.count + '）' : ''));
    });
    if (h.ok === false) msgs.push('服务状态异常');

    if (!msgs.length) {
      alertBox.style.display = 'none';
      return;
    }

    alertBox.style.display = '';
    alertBox.style.background = 'rgba(220,38,38,.06)';
    alertBox.style.borderColor = 'var(--err)';
    mount(alertBox, [
      el('h2', { style: { color: 'var(--err)' } }, '需要注意'),
      ...msgs.slice(0, 6).map((m) => el('p', {
        style: { fontSize: '13px', margin: '4px 0' },
      }, '⚠ ' + m)),
    ]);
  }

  /* ---------------- 大数字 ---------------- */

  function renderStats() {
    const st = state.data.stats || {};
    const sp = state.data.spend || {};
    const daily = sp.daily || {};

    const cards = [
      bigCard('项目', String(st.projects ?? 0), 'var(--blue)'),
      bigCard('集数', String(st.chapters ?? 0), 'var(--blue)'),
      bigCard('成片', String(st.videos ?? 0), 'var(--accent)'),
      bigCard('角色', String(st.characters ?? 0), 'var(--dim)'),
      bigCard('累计花费', '¥' + Number(daily.total || 0).toFixed(2),
        'var(--accent)'),
      bigCard('今日花费', '¥' + Number(daily.today || 0).toFixed(2),
        'var(--dim)'),
    ];

    mount(statBox, [
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(120px,1fr))',
                 gap: '12px' },
      }, cards),
    ]);
  }

  function bigCard(label, value, color) {
    return el('div', {
      style: { padding: '14px', borderRadius: '10px',
               background: 'var(--panel2)' },
    }, [
      el('div', { class: 'muted', style: { fontSize: '12px' } }, label),
      el('div', {
        style: { fontSize: '24px', fontWeight: '700', color: color,
                 lineHeight: '1.3', marginTop: '4px' },
      }, value),
    ]);
  }

  /* ---------------- 项目卡片 ---------------- */

  function renderProjects() {
    const d = state.data.projects;
    const list = Array.isArray(d) ? d : ((d && d.projects) || []);

    const children = [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px' },
      }, [
        el('h2', { style: { margin: '0' } }, '项目'),
        el('span', { class: 'muted' }, list.length + ' 个'),
      ]),
    ];

    if (!list.length) {
      children.push(el('p', { class: 'muted' }, '还没有项目'));
      mount(projBox, children);
      return;
    }

    children.push(el('div', {
      style: { display: 'grid',
               // auto-fit 而不是 auto-fill：只有一个项目时折叠空列，卡片占满整行。
               // auto-fill 会保留空列，单项目只占一半宽，右边空一大块。
               gridTemplateColumns: 'repeat(auto-fit,minmax(240px,1fr))',
               gap: '14px', marginTop: '12px' },
    }, list.map((p) => projectCard(p))));

    mount(projBox, children);
  }

  function projectCard(p) {
    const name = typeof p === 'string' ? p : p.name;
    const chapters = (typeof p === 'object' && p.chapters) || [];
    const withVideo = chapters.filter((c) => c.video).length;
    const cover = (typeof p === 'object' && p.cover_thumb) || '';

    // 封面图：取第一集的第一个镜头。加载失败不显示破图。
    const coverBox = el('div', {
      style: { width: '76px', height: '112px', flex: '0 0 76px',
               borderRadius: '6px', overflow: 'hidden',
               background: 'var(--panel2)' },
    });
    if (cover) {
      const img = el('img', {
        loading: 'lazy',
        style: { width: '100%', height: '100%', objectFit: 'cover' },
      });
      img.src = cover;
      img.addEventListener('error', () => { img.style.display = 'none'; });
      coverBox.appendChild(img);
    }

    const card = el('div', {
      style: { display: 'flex', gap: '12px', padding: '12px',
               border: '1px solid var(--line)', borderRadius: '10px',
               cursor: 'pointer', background: 'var(--panel)' },
      onclick: () => { location.hash = '#/chapter'; },
    }, [
      coverBox,
      el('div', { style: { minWidth: '0', flex: '1' } }, [
        el('div', {
          style: { fontWeight: '600', fontSize: '14px',
                   overflow: 'hidden', textOverflow: 'ellipsis',
                   whiteSpace: 'nowrap' },
        }, name),
        el('div', { class: 'muted', style: { fontSize: '12px',
                                            marginTop: '4px' } },
          chapters.length + ' 集 · ' + withVideo + ' 集已成片'),
        el('div', { style: { display: 'flex', gap: '6px',
                             marginTop: '8px', flexWrap: 'wrap' } }, [
          pill(withVideo === chapters.length && chapters.length
            ? '已完成' : '进行中',
          withVideo === chapters.length && chapters.length
            ? 'var(--accent)' : 'var(--warn)'),
          (typeof p === 'object' && p.characters)
            ? pill(p.characters + ' 角色', 'var(--dim)') : null,
        ]),
        (typeof p === 'object' && p.updated_at)
          ? el('div', { class: 'muted',
                        style: { fontSize: '11px', marginTop: '8px' } },
            '更新于 ' + p.updated_at) : null,
      ]),
    ]);

    return card;
  }

  /* ---------------- 最近任务 ---------------- */

  function renderJobs() {
    const d = state.data.jobs;
    const list = Array.isArray(d) ? d : ((d && d.jobs) || []);
    const recent = list.slice(0, 8);

    const children = [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px' },
      }, [
        el('h2', { style: { margin: '0' } }, '最近任务'),
        el('span', { class: 'muted' }, list.length + ' 条'),
      ]),
    ];

    if (!recent.length) {
      children.push(el('p', { class: 'muted' }, '还没有任务'));
      mount(jobBox, children);
      return;
    }

    children.push(el('div', { style: { marginTop: '12px' } },
      recent.map((j) => {
        const p = j.progress || {};
        const total = p.total || 0;
        const done = p.done || 0;
        const pct = total ? Math.round(done / total * 100) : 0;

        return el('div', {
          style: { display: 'flex', alignItems: 'center', gap: '12px',
                   padding: '9px 0', borderTop: '1px solid var(--line)',
                   flexWrap: 'wrap' },
        }, [
          pill(statusText(j.status), statusColor(j.status)),
          el('span', {
            style: { fontSize: '13px', flex: '1 1 200px', minWidth: '0',
                     overflow: 'hidden', textOverflow: 'ellipsis',
                     whiteSpace: 'nowrap' },
          }, j.title || j.project || '—'),
          el('span', { class: 'muted', style: { fontSize: '12px' } },
            stageText(j.stage)),
          el('div', {
            style: { width: '70px', height: '6px', borderRadius: '999px',
                     background: 'var(--panel2)', overflow: 'hidden' },
          }, [el('div', {
            style: { height: '100%', width: pct + '%',
                     background: 'var(--accent)' },
          })]),
          el('span', { class: 'muted',
                       style: { fontSize: '12px', minWidth: '42px' } },
            pct + '%'),
          el('span', { class: 'muted', style: { fontSize: '11px' } },
            fmtTime(j.created_at)),
        ]);
      })));
    mount(jobBox, children);
  }

  /* ---------------- 系统状态 ---------------- */

  function renderSystem() {
    const h = state.data.health || {};
    const g = state.data.gpu || {};
    const disk = h.disk || {};
    const a = state.data.auth || {};

    const gpus = g.gpus || [];
    const g0 = gpus[0];

    mount(sysBox, [
      el('h2', {}, '系统'),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(140px,1fr))',
                 gap: '14px' },
      }, [
        kv('服务', h.ok ? '正常' : '异常',
          h.ok ? 'var(--accent)' : 'var(--err)'),
        kv('登录', a.enabled ? '已启用' : '未启用（开发）',
          a.enabled ? 'var(--accent)' : 'var(--dim)'),
        kv('磁盘剩余', (disk.free_gb ?? '—') + ' GB'),
        kv('projects', (disk.projects_mb ?? 0).toFixed(0) + ' MB',
          disk.over_limit ? 'var(--err)' : 'inherit'),
        g0
          ? kv('GPU', g0.name.replace(/^NVIDIA\s+/, '').slice(0, 22),
            'var(--dim)')
          : kv('GPU', '未检测到'),
        g0
          ? kv('显存', g0.mem_used_mb + ' / ' + g0.mem_total_mb + ' MB')
          : null,
      ].filter(Boolean)),
    ]);
  }
}

/* ---------------- 工具 ---------------- */

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '14px', fontWeight: '600', color: color || 'inherit',
               marginTop: '2px' },
    }, String(v)),
  ]);
}

function pill(text, color) {
  return el('span', {
    style: {
      display: 'inline-block', padding: '1px 9px', borderRadius: '999px',
      fontSize: '11px', border: '1px solid ' + color, color: color,
      whiteSpace: 'nowrap',
    },
  }, text);
}

function statusText(s) {
  const m = {
    done: '完成', failed: '失败', stale: '已中断', running: '运行中',
    queued: '排队中', pending: '等待', cancelled: '已取消',
  };
  return m[s] || String(s || '—');
}

function statusColor(s) {
  if (s === 'done') return 'var(--accent)';
  if (s === 'failed') return 'var(--err)';
  if (s === 'stale') return 'var(--warn)';
  if (s === 'running') return 'var(--blue)';
  return 'var(--dim)';
}

function stageText(k) {
  const m = {
    script: '剧本', image: '出图', video: '视频', tts: '配音',
    bgm: '配乐', edit: '剪辑', report: '报告', audio: '音频',
  };
  return m[k] || String(k || '—');
}
