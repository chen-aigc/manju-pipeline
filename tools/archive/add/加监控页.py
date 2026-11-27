# -*- coding: utf-8 -*-
"""给 Web 前端加实时监控页。

新增：
    1. nav 加「实时监控」按钮
    2. 新增 view-monitor section
    3. show() 加分支
    4. 实时轮询 JS（2 秒一次）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'

c = io.open(HTML, encoding='utf-8').read()
orig_len = len(c)

# ---------- 1. nav 加按钮 ----------
old_nav = '''      <button data-view="story">剧情状态</button>'''
new_nav = '''      <button data-view="monitor">实时监控</button>
      <button data-view="story">剧情状态</button>'''
assert old_nav in c, "nav 未找到"
c = c.replace(old_nav, new_nav, 1)

# ---------- 2. 加 section（插在 view-story 之前） ----------
story_start = c.index('<section id="view-story"')

monitor_section = '''  <!-- ============ 实时监控 ============ -->
  <section id="view-monitor" class="hide">
    <div class="panel">
      <h2>实时监控 <span class="muted" id="monitorClock"></span></h2>
      <div class="row">
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button class="ghost" id="btnMonitorToggle">开始轮询</button>
          <label style="display:flex;align-items:center;gap:6px;">
            <input type="checkbox" id="monitorAuto" checked> 自动刷新
          </label>
          <span class="muted">间隔</span>
          <select id="monitorInterval">
            <option value="1000">1 秒</option>
            <option value="2000" selected>2 秒</option>
            <option value="5000">5 秒</option>
          </select>
        </div>
      </div>
      <p class="muted" id="monitorMeta">点「开始轮询」后，这里会显示所有任务的实时进度。</p>
    </div>

    <!-- 任务卡片列表 -->
    <div id="monitorJobs"></div>
  </section>

'''

c = c[:story_start] + monitor_section + c[story_start:]

# ---------- 3. show() 加分支 ----------
old_show = """  ['home','job','chapter','memory','logs','story','audit','settings'].forEach(k => {"""
new_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','settings'].forEach(k => {"""
assert old_show in c, "show() 列表未找到"
c = c.replace(old_show, new_show, 1)

old_show2 = """  if (v === 'story') initStory();"""
new_show2 = """  if (v === 'monitor') initMonitor();
  if (v === 'story') initStory();"""
assert old_show2 in c, "show() 分支未找到"
c = c.replace(old_show2, new_show2, 1)

# ---------- 4. 加 JS（在 show() 前） ----------
js = '''
/* ================= 实时监控 ================= */
let MONITOR = {
  timer: null,
  running: false,
  interval: 2000,
  lastJobs: [],
};

function initMonitor() {
  const btn = $('#btnMonitorToggle');
  if (btn && !btn.dataset.bound) {
    btn.dataset.bound = '1';
    btn.onclick = toggleMonitor;
  }
  const sel = $('#monitorInterval');
  if (sel && !sel.dataset.bound) {
    sel.dataset.bound = '1';
    sel.onchange = () => {
      MONITOR.interval = parseInt(sel.value) || 2000;
      if (MONITOR.running) {
        stopMonitor();
        startMonitor();
      }
    };
  }
  // 进入页面自动开始
  if (!MONITOR.running) startMonitor();
}

function toggleMonitor() {
  if (MONITOR.running) stopMonitor(); else startMonitor();
}

function startMonitor() {
  MONITOR.running = true;
  const btn = $('#btnMonitorToggle');
  if (btn) btn.textContent = '停止轮询';
  pollMonitor();                       // 立刻拉一次
  MONITOR.timer = setInterval(pollMonitor, MONITOR.interval);
}

function stopMonitor() {
  MONITOR.running = false;
  if (MONITOR.timer) { clearInterval(MONITOR.timer); MONITOR.timer = null; }
  const btn = $('#btnMonitorToggle');
  if (btn) btn.textContent = '开始轮询';
}

async function pollMonitor() {
  const clock = $('#monitorClock');
  if (clock) clock.textContent = '（' + new Date().toLocaleTimeString() + '）';

  try {
    // 1. 拿所有追踪中的任务
    const r1 = await fetch('/api/progress/all');
    const d1 = await r1.json();
    const active = d1.jobs || [];

    // 2. 同时拿任务列表（补上已完成但还想要的）
    const r2 = await fetch('/api/jobs?limit=10');
    const allJobs = await r2.json();
    const activeIds = new Set(active.map(j => j.job_id));

    // 3. 已完成/失败的任务也从 progress 拿（可能有历史）
    const extras = [];
    for (const j of allJobs) {
      if (activeIds.has(j.id)) continue;
      if (!['running', 'queued', 'stale'].includes(j.status)) continue;
      // 运行中但没进 progress 的，用 job 信息兜底
      extras.push({
        job_id: j.id,
        status: j.status,
        overall: { percent: (j.progress?.done || 0) / Math.max(1, (j.progress?.total || 1)) * 100 },
        current: j.stage ? { stage: j.stage, item: '' } : null,
        stages: {},
        _fallback: j,
      });
    }

    const list = active.concat(extras);
    MONITOR.lastJobs = list;
    renderMonitor(list, allJobs.length);

    // 自动停止：没有运行中的任务时停
    if (list.length === 0 && $('#monitorAuto')?.checked) {
      const meta = $('#monitorMeta');
      if (meta) meta.textContent = '当前没有运行中的任务。点「开始轮询」可重新检查。';
    }
  } catch (e) {
    const meta = $('#monitorMeta');
    if (meta) meta.textContent = '轮询失败：' + e;
  }
}

function fmtSec(s) {
  if (s === null || s === undefined || s === '') return '-';
  s = Number(s);
  if (!isFinite(s)) return '-';
  if (s < 60) return s.toFixed(1) + 's';
  const m = Math.floor(s / 60);
  const r = Math.round(s % 60);
  return m + 'm' + (r ? r + 's' : '');
}

function statusColor(st) {
  return ({
    'ok': '#2f9e44', 'done': '#2f9e44',
    'running': '#1c7ed6',
    'warn': '#f5a623', 'degraded': '#f5a623',
    'failed': '#e5484d',
    'pending': '#888', 'queued': '#888', 'skipped': '#aaa',
  })[st] || '#666';
}

function renderMonitor(list, totalJobs) {
  const box = $('#monitorJobs');
  const meta = $('#monitorMeta');
  if (!box) return;

  if (!list.length) {
    box.innerHTML = '<div class="panel"><p class="muted">没有运行中的任务。</p></div>';
    if (meta) meta.textContent = `共 ${totalJobs} 个任务，当前 0 个在运行`;
    return;
  }

  if (meta) {
    meta.textContent = `共 ${totalJobs} 个任务，当前 ${list.length} 个在运行`;
  }

  // 保留滚动位置
  const scrollPos = box.scrollTop;

  let html = '';
  for (const job of list) {
    const ov = job.overall || {};
    const cur = job.current;
    const pct = ov.percent || 0;
    const isFallback = !!job._fallback;

    html += `<div class="panel" style="border-left:4px solid ${statusColor(job.status)}">`;
    html += `<div style="display:flex;justify-content:space-between;align-items:baseline">`;
    html += `<h3 style="margin:0">任务 ${job.job_id}</h3>`;
    html += `<span style="color:${statusColor(job.status)};font-weight:600">${job.status}</span>`;
    html += `</div>`;

    // 总体进度条
    html += `<div style="margin:10px 0;background:#eee;height:22px;border-radius:4px;overflow:hidden;position:relative">`;
    html += `<div style="width:${pct}%;background:${statusColor(job.status)};height:100%;transition:width .3s"></div>`;
    html += `<div style="position:absolute;top:0;left:0;right:0;height:100%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:600;color:#333">`;
    html += `${pct.toFixed(1)}%  (${ov.done || 0}/${ov.total || 0})`;
    html += `</div></div>`;

    // 关键指标
    html += `<div style="display:flex;gap:20px;flex-wrap:wrap;font-size:13px;margin-bottom:8px">`;
    html += `<span>⏱ 已用 <b>${fmtSec(ov.elapsed)}</b></span>`;
    if (ov.eta_sec !== null && ov.eta_sec !== undefined) {
      html += `<span>⏳ 剩余 <b>${fmtSec(ov.eta_sec)}</b></span>`;
    }
    html += `<span>💰 <b>¥${(ov.cost || 0).toFixed(4)}</b></span>`;
    if (cur) {
      html += `<span>▶ 当前 <b>${cur.stage || ''}</b>`;
      if (cur.item) html += ` · ${cur.item}`;
      if (cur.elapsed) html += ` (${fmtSec(cur.elapsed)})`;
      html += `</span>`;
    }
    html += `</div>`;

    // 阶段列表
    const stages = job.stages || {};
    const sKeys = Object.keys(stages);
    if (sKeys.length) {
      html += `<table class="tbl" style="font-size:12px"><thead><tr>`;
      html += `<th>阶段</th><th>状态</th><th>进度</th><th>耗时</th><th>ETA</th><th>成本</th><th>细项</th>`;
      html += `</tr></thead><tbody>`;
      for (const sk of sKeys) {
        const s = stages[sk];
        if (!s || typeof s !== 'object') continue;
        html += `<tr>`;
        html += `<td><b>${sk}</b></td>`;
        html += `<td style="color:${statusColor(s.status)};font-weight:600">${s.status || ''}</td>`;
        html += `<td>${s.done || 0}/${s.total || 0} (${(s.percent || 0).toFixed(1)}%)</td>`;
        html += `<td>${fmtSec(s.elapsed)}</td>`;
        html += `<td>${fmtSec(s.eta_sec)}</td>`;
        html += `<td>¥${(s.cost || 0).toFixed(4)}</td>`;
        const cnt = s.counts || {};
        html += `<td class="muted" style="font-size:11px">`;
        if (cnt.done) html += `✓${cnt.done} `;
        if (cnt.running) html += `▶${cnt.running} `;
        if (cnt.failed) html += `<span style="color:#e5484d">✗${cnt.failed}</span> `;
        if (cnt.skipped) html += `↷${cnt.skipped}`;
        html += `</td>`;
        html += `</tr>`;
      }
      html += `</tbody></table>`;

      // 当前阶段的细项（如果有）
      if (cur && stages[cur.stage]) {
        const st = stages[cur.stage];
        const items = st.items || {};
        const itemKeys = Object.keys(items).sort();
        if (itemKeys.length) {
          html += `<details style="margin-top:6px"><summary style="cursor:pointer;font-size:12px" class="muted">`;
          html += `展开 ${cur.stage} 阶段 ${itemKeys.length} 个细项</summary>`;
          html += `<table class="tbl" style="font-size:11px;margin-top:6px"><thead><tr>`;
          html += `<th>细项</th><th>状态</th><th>耗时</th><th>成本</th><th>说明/日志</th>`;
          html += `</tr></thead><tbody>`;
          for (const ik of itemKeys) {
            const it = items[ik];
            html += `<tr>`;
            html += `<td>${it.label || ik}</td>`;
            html += `<td style="color:${statusColor(it.status)}">${it.status}</td>`;
            html += `<td>${fmtSec(it.elapsed)}</td>`;
            html += `<td>${(it.cost || 0) > 0 ? '¥' + it.cost.toFixed(3) : '-'}</td>`;
            html += `<td style="font-size:10px" class="muted">`;
            if (it.error) html += `<span style="color:#e5484d">${it.error}</span>`;
            else if (it.logs && it.logs.length) html += it.logs[it.logs.length-1];
            else if (it.detail && it.detail.skip_reason) html += '跳过：' + it.detail.skip_reason;
            html += `</td>`;
            html += `</tr>`;
          }
          html += `</tbody></table></details>`;
        }
      }
    } else if (isFallback) {
      html += `<p class="muted" style="font-size:12px">（该任务没有细项进度记录）</p>`;
    }

    // 最近日志
    if (job.recent_logs && job.recent_logs.length) {
      html += `<details style="margin-top:6px"><summary style="cursor:pointer;font-size:12px" class="muted">`;
      html += `最近日志（${job.recent_logs.length} 条）</summary>`;
      html += `<pre style="font-size:11px;max-height:200px;overflow:auto;background:#f5f5f5;padding:8px;border-radius:4px;margin-top:6px">`;
      html += job.recent_logs.slice(-40).join('\\n');
      html += `</pre></details>`;
    }

    html += `</div>`;
  }

  box.innerHTML = html;
  box.scrollTop = scrollPos;
}

'''

marker = 'function show(v) {'
assert marker in c, "show() 未找到"
c = c.replace(marker, js + marker, 1)

io.open(HTML, 'w', encoding='utf-8').write(c)
print('已修改 index.html')
print('  原长度: %d' % orig_len)
print('  新长度: %d' % len(c))
print('  新增: %d 字符' % (len(c) - orig_len))
