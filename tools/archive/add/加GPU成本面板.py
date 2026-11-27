# -*- coding: utf-8 -*-
"""监控页加：GPU 面板、成本面板、告警条"""

import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

# ---------- 1. 在监控页顶部加 告警条 + GPU 面板 + 成本面板 ----------
old_head = '''      <p class="muted" id="monitorMeta">点「开始轮询」后，这里会显示所有任务的实时进度。</p>
    </div>'''

new_head = '''      <p class="muted" id="monitorMeta">点「开始轮询」后，这里会显示所有任务的实时进度。</p>
    </div>

    <!-- 告警条 -->
    <div id="monitorAlerts" style="display:none"></div>

    <!-- GPU + 成本 双栏 -->
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px">
      <div class="panel">
        <h3 style="margin-top:0">🖥 GPU <span class="muted" id="gpuMeta" style="font-size:12px;font-weight:400"></span></h3>
        <div id="gpuBody" class="muted">加载中...</div>
      </div>
      <div class="panel">
        <h3 style="margin-top:0">💰 成本 <span class="muted" id="spendMeta" style="font-size:12px;font-weight:400"></span></h3>
        <div id="spendBody" class="muted">加载中...</div>
      </div>
    </div>'''

assert old_head in c, "监控页头部未找到"
c = c.replace(old_head, new_head, 1)

# ---------- 2. JS：pollMonitor 里追加 GPU/成本/告警刷新 ----------
old_poll = '''    const list = active.concat(extras);
    MONITOR.lastJobs = list;
    renderMonitor(list, allJobs.length);'''

new_poll = '''    const list = active.concat(extras);
    MONITOR.lastJobs = list;
    renderMonitor(list, allJobs.length);

    // 并行刷新 GPU / 成本 / 告警
    refreshGpu();
    refreshSpend();
    refreshAlerts();'''

assert old_poll in c, "pollMonitor 未找到"
c = c.replace(old_poll, new_poll, 1)

# ---------- 3. 加 GPU/成本/告警 的 JS 函数 ----------
js = '''
/* ================= GPU / 成本 / 告警 ================= */
async function refreshGpu() {
  const body = $('#gpuBody');
  const meta = $('#gpuMeta');
  if (!body) return;
  try {
    const r = await fetch('/api/gpu');
    const d = await r.json();
    if (!d.available) {
      body.innerHTML = '<p class="muted">本机没有可监控的 GPU（未装 nvidia-smi）</p>';
      if (meta) meta.textContent = '';
      return;
    }
    const gs = d.gpus || [];
    const s = d.summary || {};
    if (meta) {
      meta.textContent = `${gs.length} 卡 · ${s.peak_temp_c || 0}°C · ${s.power_w || 0}W`;
    }
    let h = '';
    for (const g of gs) {
      const memPct = g.mem_pct || 0;
      const utilPct = g.util_pct || 0;
      const memColor = memPct > 90 ? '#e5484d' : (memPct > 75 ? '#f5a623' : '#1c7ed6');
      const utilColor = utilPct > 90 ? '#e5484d' : '#2f9e44';
      h += `<div style="margin-bottom:10px;font-size:13px">`;
      h += `<div><b>${g.name}</b></div>`;

      // 显存条
      h += `<div style="margin-top:4px">显存 <b>${g.mem_used_mb.toFixed(0)}</b> / ${g.mem_total_mb.toFixed(0)} MB (${memPct.toFixed(1)}%)</div>`;
      h += `<div style="background:#eee;height:14px;border-radius:3px;overflow:hidden">`;
      h += `<div style="width:${memPct}%;background:${memColor};height:100%;transition:width .4s"></div>`;
      h += `</div>`;

      // 利用率条
      h += `<div style="margin-top:4px">利用率 <b>${utilPct.toFixed(1)}%</b>　温度 ${g.temp_c}°C　功耗 ${g.power_w}W</div>`;
      h += `<div style="background:#eee;height:14px;border-radius:3px;overflow:hidden">`;
      h += `<div style="width:${utilPct}%;background:${utilColor};height:100%;transition:width .4s"></div>`;
      h += `</div>`;

      // 进程
      if (g.processes && g.processes.length) {
        h += `<details style="margin-top:4px"><summary style="cursor:pointer;font-size:11px" class="muted">`;
        h += `${g.processes.length} 个进程</summary><div style="font-size:11px">`;
        for (const p of g.processes.slice(0, 8)) {
          const nm = (p.name || '').split('\\\\').pop();
          h += `<div>· ${nm} (PID ${p.pid}) ${p.mem_mb ? p.mem_mb.toFixed(0)+' MB' : ''}</div>`;
        }
        h += `</div></details>`;
      }

      // 任务的 GPU 消耗
      if (MONITOR.lastJobs.length) {
        h += `<div style="margin-top:6px;font-size:12px" class="muted">`;
        h += `任务算力：见下方每个任务卡片`;
        h += `</div>`;
      }

      h += `</div>`;
    }
    body.innerHTML = h;
  } catch (e) {
    body.innerHTML = '<p class="muted">读取失败：' + e + '</p>';
  }
}

async function refreshSpend() {
  const body = $('#spendBody');
  const meta = $('#spendMeta');
  if (!body) return;
  try {
    const r = await fetch('/api/spend?days=7');
    const d = await r.json();
    const daily = d.daily || {};
    const today = daily.today || 0;
    const budget = d.budget || {};
    if (meta) {
      const limit = budget.daily || 0;
      meta.textContent = limit > 0
        ? `今日 ¥${today.toFixed(2)} / 上限 ¥${limit.toFixed(0)}`
        : `今日 ¥${today.toFixed(2)}`;
    }

    let h = `<div style="font-size:13px">`;
    h += `<div>今日 <b style="font-size:18px;color:#1c7ed6">¥${today.toFixed(4)}</b></div>`;

    // 预算条
    if (budget.daily > 0) {
      const pct = Math.min(100, today / budget.daily * 100);
      const color = pct > 90 ? '#e5484d' : (pct > 70 ? '#f5a623' : '#2f9e44');
      h += `<div style="margin:6px 0;background:#eee;height:12px;border-radius:3px;overflow:hidden">`;
      h += `<div style="width:${pct}%;background:${color};height:100%"></div></div>`;
      h += `<div class="muted" style="font-size:11px">剩余 ¥${(budget.daily - today).toFixed(2)}</div>`;
    }

    // 最近几天
    const days = daily.days || [];
    if (days.length > 1) {
      h += `<div style="margin-top:8px" class="muted">最近 ${days.length} 天：</div>`;
      h += `<table class="tbl" style="font-size:11px;margin-top:4px"><tbody>`;
      for (const x of days) {
        h += `<tr><td>${x.date}</td><td style="text-align:right">¥${x.amount.toFixed(4)}</td></tr>`;
      }
      h += `</tbody></table>`;
    }

    // 任务成本排行
    const jobs = d.jobs || [];
    if (jobs.length) {
      h += `<div style="margin-top:8px" class="muted">任务成本（前 5）：</div>`;
      h += `<table class="tbl" style="font-size:11px;margin-top:4px"><thead><tr>`;
      h += `<th>任务</th><th>总成本</th><th>镜数</th><th>均镜</th></tr></thead><tbody>`;
      for (const j of jobs.slice(0, 5)) {
        h += `<tr><td class="muted">${j.job_id}</td>`;
        h += `<td style="text-align:right">¥${j.total.toFixed(3)}</td>`;
        h += `<td>${j.shot_count}</td>`;
        h += `<td>¥${j.avg_per_shot.toFixed(3)}</td></tr>`;
      }
      h += `</tbody></table>`;
    }

    h += `</div>`;
    body.innerHTML = h;
  } catch (e) {
    body.innerHTML = '<p class="muted">读取失败：' + e + '</p>';
  }
}

async function refreshAlerts() {
  const box = $('#monitorAlerts');
  if (!box) return;
  try {
    const r = await fetch('/api/alerts');
    const d = await r.json();
    const items = d.alerts || [];
    if (!items.length) {
      box.style.display = 'none';
      box.innerHTML = '';
      return;
    }
    box.style.display = 'block';
    let h = '';
    for (const a of items) {
      const color = a.level === 'error' ? '#e5484d' : '#f5a623';
      h += `<div class="panel" style="border-left:4px solid ${color};margin-bottom:8px;padding:10px 14px">`;
      h += `<b style="color:${color}">${a.level === 'error' ? '🔴 超限' : '🟡 接近上限'}</b> `;
      h += `${a.msg}`;
      if (a.limit) {
        h += ` <span class="muted" style="font-size:11px">（${a.kind}）</span>`;
      }
      h += `</div>`;
    }
    box.innerHTML = h;
  } catch (e) { /* 静默 */ }
}

'''

marker = '/* ================= 实时监控 ================= */'
assert marker in c, "监控 JS 标记未找到"
c = c.replace(marker, js + marker, 1)

io.open(HTML, 'w', encoding='utf-8').write(c)
print('已修改 index.html')
print('  原长度: %d' % orig)
print('  新长度: %d' % len(c))
print('  新增: %d 字符' % (len(c) - orig))
