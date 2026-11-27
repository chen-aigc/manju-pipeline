/**
 * 用量页：花了多少钱、花在哪、哪台机器花的。
 *
 * 三个维度：
 *   按天   —— 看趋势
 *   按任务 —— 看单集成本
 *   按机器 —— 多台机器跑任务时，看谁花了多少
 *
 * 多机成本的机制：子机器跑完把记录 POST 到中心（SPEND_REPORT_URL），
 * 中心按 (node, remote_id) 去重后落库。所以这里的「按机器」表
 * 是本机 + 所有上报来的机器。
 */
import { Spend, Usage, authHeaders } from '../api.js';
import { el, mount, table, toast } from '../utils.js';

// 渲染 用量页：花了多少钱、花在哪、哪台机器花的
export async function render(view) {
  const state = { data: null, nodeData: null, report: null };

  const head = el('div', { class: 'panel' });
  const nodeBox = el('div', { class: 'panel' });
  const trendBox = el('div', { class: 'panel' });
  const jobBox = el('div', { class: 'panel' });
  mount(view, [head, nodeBox, trendBox, jobBox]);

  await load();

  async function load() {
    head.innerHTML = '';
    head.appendChild(el('h2', {}, '用量 · 加载中…'));
    const [sp, us, rp] = await Promise.allSettled([
      Spend.summary(), Usage.list(), Usage.reportStatus(),
    ]);
    state.data = sp.status === 'fulfilled' ? sp.value : null;
    state.nodeData = us.status === 'fulfilled' ? us.value : null;
    state.report = rp.status === 'fulfilled' ? rp.value : null;
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderNodes();
    renderDaily();
    renderJobs();
  }

  function renderHead() {
    const d = state.data || {};
    const daily = d.daily || {};
    const budget = d.budget || {};
    const rep = state.report || {};

    const children = [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '用量'),
        el('button', { class: 'ghost', onclick: () => load() }, '刷新'),
        el('button', {
          class: 'ghost',
          style: { marginLeft: 'auto' },
          onclick: exportXlsx,
        }, '⬇ 导出 Excel'),
      ]),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))',
                 gap: '16px', marginTop: '12px' },
      }, [
        kv('今日', '¥' + Number(daily.today || 0).toFixed(4), 'var(--accent)'),
        kv('累计', '¥' + Number(daily.total || 0).toFixed(4)),
        kv('有记录的天数', String((daily.days || []).length)),
        kv('预算', budget.limit_yuan !== undefined
          ? ('¥' + Number(budget.limit_yuan).toFixed(2))
          : '未设置'),
      ]),
    ];

    // 上报状态：开了才显示，没开就说一句怎么开
    const repLine = el('div', {
      class: 'muted',
      style: { fontSize: '12px', marginTop: '12px', lineHeight: '1.8' },
    });

    if (rep.enabled) {
      repLine.appendChild(el('div', {}, [
        el('span', { style: { color: 'var(--accent)' } }, '● 正在上报'),
        el('span', {}, ' 到 ' + (rep.url || '—')),
        el('span', {}, ' · 本机名 ' + (rep.node || '—')),
        el('span', {}, rep.pending
          ? ' · 队列中 ' + rep.pending + ' 条待发'
          : ' · 队列已清空'),
        el('span', {}, rep.has_key ? ' · 已配密钥' : ' · 未配密钥'),
      ]));
    } else {
      repLine.appendChild(el('div', {}, [
        el('span', { color: 'var(--dim)' }, '○ 单机模式'),
        el('span', {},
          '　想让多台机器的成本汇总到一处，在子机器的 .env 里配 '
          + 'SPEND_REPORT_URL=http://中心机器地址:8501'),
      ]));
    }
    children.push(repLine);
    mount(head, children);
  }

  /* ---------------- 按机器 ---------------- */

  function renderNodes() {
    const d = state.nodeData || {};
    const st = (d.stats) || {};
    const nodes = st.by_node || [];
    const total = st.total || {};

    if (!nodes.length) {
      mount(nodeBox, []);
      return;
    }

    const rows = nodes.map((n) => ({
      node: n.node || '(未命名)',
      calls: String(n.n ?? 0),
      images: String(n.images ?? 0),
      seconds: Number(n.seconds || 0).toFixed(1) + 's',
      tokens: String(n.tokens ?? 0),
      cost: '¥' + Number(n.cost_yuan || 0).toFixed(4),
      pct: total.cost_yuan
        ? (Number(n.cost_yuan || 0) / total.cost_yuan * 100).toFixed(1) + '%'
        : '—',
      _cost: Number(n.cost_yuan || 0),
    }));

    mount(nodeBox, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '按机器'),
        el('span', { class: 'muted' }, nodes.length + ' 台'),
      ]),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '每台机器各记各的账，上报到中心后在这里汇总。'),
      table([
        { key: 'node', label: '机器' },
        { key: 'calls', label: '调用' },
        { key: 'images', label: '出图' },
        { key: 'seconds', label: '视频时长' },
        { key: 'tokens', label: 'tokens' },
        { key: 'cost', label: '花费' },
        { key: 'pct', label: '占比' },
      ], rows),
    ]);
  }

  /* ---------------- 按天 ---------------- */

  function renderDaily() {
    const d = state.data || {};
    const days = (d.daily || {}).days || [];

    mount(trendBox, [
      el('h2', {}, '按天（' + days.length + ' 天）'),
      table([
        { key: 'date', label: '日期' },
        { key: 'amount', label: '金额（元）',
          fmt: (v) => '¥' + Number(v || 0).toFixed(4) },
        { key: 'bar', label: '占比',
          fmt: (v, r) => makeBar(r.amount, maxOf(days)) },
      ], days, '没有成本记录'),
    ]);
  }

  /* ---------------- 按任务 ---------------- */

  function renderJobs() {
    const d = state.data || {};
    const jobs = d.jobs || [];

    const rows = jobs.slice(0, 40).map((j) => {
      const bd = j.breakdown || {};
      return {
        job: j.job_id || '—',
        total: '¥' + Number(j.total || 0).toFixed(4),
        shots: j.shot_count || 0,
        avg: '¥' + Number(j.avg_per_shot || 0).toFixed(4),
        detail: Object.entries(bd)
          .map(([k, v]) => stageText(k) + ' ¥' + Number(v).toFixed(2))
          .join(' ｜ ') || '—',
      };
    });

    mount(jobBox, [
      el('h2', {}, '按任务（' + jobs.length + '）'),
      table([
        { key: 'job', label: '任务' },
        { key: 'total', label: '总花费' },
        { key: 'shots', label: '镜数' },
        { key: 'avg', label: '每镜' },
        { key: 'detail', label: '分阶段' },
      ], rows, '没有任务成本'),
    ]);
  }

  /** 下载 xlsx。用 fetch + blob 而不是直接 a 标签，
   *  因为以后开了登录鉴权，a 标签带不上 Authorization 头。 */
  async function exportXlsx() {
    try {
      const r = await fetch('/api/usage/export.xlsx', {
        headers: authHeaders(),
      });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const blob = await r.blob();

      let name = '用量明细.xlsx';
      const cd = r.headers.get('Content-Disposition') || '';
      const m = cd.match(/filename\*=utf-8''([^;]+)/i)
        || cd.match(/filename="?([^"]+)"?/i);
      if (m) {
        try {
          name = decodeURIComponent(m[1]);
        } catch (e) {
          name = m[1];
        }
      }

      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      toast('已导出 ' + name);
    } catch (e) {
      toast('导出失败：' + e.message);
    }
  }
}

function maxOf(days) {
  return days.reduce((m, x) => Math.max(m, Number(x.amount || 0)), 0) || 1;
}

function makeBar(v, max) {
  const pct = Math.max(2, Math.round(Number(v || 0) / max * 100));
  const outer = el('div', {
    style: { width: '100px', height: '8px', background: 'var(--panel2)',
             borderRadius: '999px', overflow: 'hidden' },
  });
  outer.appendChild(el('div', {
    style: { height: '100%', width: pct + '%',
             background: 'var(--blue)' },
  }));
  return outer;
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '18px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}

function stageText(k) {
  const m = {
    script: '剧本', image: '出图', video: '视频', tts: '配音',
    bgm: '配乐', edit: '剪辑', report: '报告', audio: '音频',
  };
  return m[k] || String(k || '—');
}
