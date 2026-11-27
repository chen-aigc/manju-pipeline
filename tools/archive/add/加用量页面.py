# -*- coding: utf-8 -*-
"""加「用量」页面到 index.html。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
html = io.open(P, encoding='utf-8').read()

# 1. 导航加按钮
old_nav = '''      <button data-view="monitor">实时监控</button>'''
new_nav = '''      <button data-view="monitor">实时监控</button>
      <button data-view="usage">用量</button>'''
if old_nav in html:
    html = html.replace(old_nav, new_nav, 1)
    print("✅ 导航已加「用量」")
else:
    print("⚠️ 导航 anchor 不匹配")

# 2. 页面主体（插在 view-resources 前）
anchor = '<section id="view-resources"'
PAGE = '''<section id="view-usage" class="hide">
    <div class="panel">
      <h2>用量统计</h2>
      <p class="muted" style="margin-bottom:16px;">
        每次调用模型产生的消耗都会记进数据库（projects/.usage.db）。
      </p>

      <div id="usageCards" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:20px;"></div>

      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:16px;">
        <select id="usageProject" style="padding:6px 10px;border:1px solid #d8dee6;border-radius:8px;"><option value="">全部项目</option></select>
        <select id="usageStage" style="padding:6px 10px;border:1px solid #d8dee6;border-radius:8px;">
          <option value="">全部阶段</option>
          <option value="script">剧本</option>
          <option value="image">出图</option>
          <option value="video">视频</option>
          <option value="tts">配音</option>
          <option value="bgm">配乐</option>
          <option value="edit">剪辑</option>
          <option value="scene3d">3D</option>
          <option value="radio">电台</option>
        </select>
        <button class="btn ghost" id="btnUsageRefresh">刷新</button>
        <span class="muted" id="usageInfo" style="font-size:12px;"></span>
      </div>
    </div>

    <div class="panel">
      <h2>按阶段</h2>
      <div id="usageByStage"></div>
    </div>

    <div class="panel">
      <h2>按服务商</h2>
      <div id="usageByProvider"></div>
    </div>

    <div class="panel">
      <h2>最近调用</h2>
      <div id="usageRows"></div>
    </div>
  </section>

  '''

if anchor in html:
    html = html.replace(anchor, PAGE + anchor, 1)
    print("✅ 页面已插入")
else:
    print("⚠️ 页面 anchor 不匹配")

# 3. show() 里加初始化
old_show = "  if (v === 'monitor') initMonitor();"
new_show = "  if (v === 'monitor') initMonitor();\n  if (v === 'usage') initUsage();"
if old_show in html:
    html = html.replace(old_show, new_show, 1)
    print("✅ show() 已挂 initUsage")
else:
    print("⚠️ show() anchor 不匹配")

# 4. JS 逻辑
JS_ANCHOR = '/* ---------------- 画风设置 ---------------- */'
JS = r'''/* ---------------- 用量统计 ---------------- */
function fmtYuan(v) {
  const n = Number(v || 0);
  if (n >= 100) return '¥' + n.toFixed(0);
  if (n >= 1) return '¥' + n.toFixed(2);
  return '¥' + n.toFixed(4);
}

function fmtNum(v) {
  const n = Number(v || 0);
  if (n >= 1000000) return (n / 1000000).toFixed(2) + 'M';
  if (n >= 10000) return (n / 1000).toFixed(1) + 'K';
  return String(n);
}

async function initUsage() {
  /* 项目下拉 */
  try {
    const list = await api('/api/projects');
    const sel = $('#usageProject');
    const cur = sel.value;
    sel.innerHTML = '<option value="">全部项目</option>'
      + (list || []).map(p =>
        '<option value="' + p.name + '">' + p.name + '</option>').join('');
    sel.value = cur || '';
    sel.onchange = loadUsage;
  } catch (e) { /* 忽略 */ }

  $('#usageStage').onchange = loadUsage;
  $('#btnUsageRefresh').onclick = loadUsage;

  loadUsage();
}

async function loadUsage() {
  const project = $('#usageProject').value;
  const stage = $('#usageStage').value;

  const qs = new URLSearchParams();
  if (project) qs.set('project', project);
  if (stage) qs.set('stage', stage);
  qs.set('limit', '100');

  try {
    const d = await api('/api/usage?' + qs.toString());
    const t = (d.stats && d.stats.total) || {};

    /* 卡片 */
    const cards = [
      ['总调用', fmtNum(t.calls), '次'],
      ['总成本', fmtYuan(t.cost_yuan), ''],
      ['tokens', fmtNum(t.tokens), ''],
      ['出图', fmtNum(t.images), '张'],
      ['视频', (t.seconds || 0).toFixed(1), '秒'],
      ['配音', fmtNum(t.chars), '字'],
    ];
    $('#usageCards').innerHTML = cards.map(c =>
      '<div style="background:#f7f9fc;border:1px solid #e6ebf2;border-radius:10px;padding:14px;">'
      + '<div class="muted" style="font-size:12px;margin-bottom:6px;">' + c[0] + '</div>'
      + '<div style="font-size:20px;font-weight:600;">' + c[1]
      + '<span style="font-size:12px;font-weight:400;color:#8b95a5;margin-left:4px;">'
      + c[2] + '</span></div></div>').join('');

    /* 按阶段 */
    const byStage = (d.stats && d.stats.by_stage) || [];
    $('#usageByStage').innerHTML = byStage.length
      ? '<table style="width:100%;font-size:13px;border-collapse:collapse;">'
        + '<tr style="text-align:left;color:#8b95a5;"><th>阶段</th><th>调用</th>'
        + '<th>成本</th><th>tokens</th><th>图/秒/字</th></tr>'
        + byStage.map(x => '<tr style="border-top:1px solid #eef2f7;">'
          + '<td style="padding:8px 0;">' + (x.stage || '-') + '</td>'
          + '<td>' + (x.n || 0) + '</td>'
          + '<td>' + fmtYuan(x.cost_yuan) + '</td>'
          + '<td>' + fmtNum(x.tokens) + '</td>'
          + '<td>' + (x.images || 0) + ' / '
          + (x.seconds || 0).toFixed(1) + ' / '
          + (x.chars || 0) + '</td></tr>').join('')
        + '</table>'
      : '<p class="muted">没有数据</p>';

    /* 按服务商 */
    const byProv = (d.stats && d.stats.by_provider) || [];
    $('#usageByProvider').innerHTML = byProv.length
      ? '<table style="width:100%;font-size:13px;border-collapse:collapse;">'
        + '<tr style="text-align:left;color:#8b95a5;"><th>服务商</th><th>模型</th>'
        + '<th>调用</th><th>成本</th><th>tokens</th></tr>'
        + byProv.map(x => '<tr style="border-top:1px solid #eef2f7;">'
          + '<td style="padding:8px 0;">' + (x.provider || '-') + '</td>'
          + '<td class="muted">' + (x.model || '-') + '</td>'
          + '<td>' + (x.n || 0) + '</td>'
          + '<td>' + fmtYuan(x.cost_yuan) + '</td>'
          + '<td>' + fmtNum(x.tokens) + '</td></tr>').join('')
        + '</table>'
      : '<p class="muted">没有数据</p>';

    /* 明细 */
    const rows = d.rows || [];
    $('#usageRows').innerHTML = rows.length
      ? '<div style="max-height:500px;overflow:auto;">'
        + '<table style="width:100%;font-size:12px;border-collapse:collapse;">'
        + '<tr style="text-align:left;color:#8b95a5;position:sticky;top:0;background:#fff;">'
        + '<th>时间</th><th>项目</th><th>镜</th><th>阶段</th>'
        + '<th>服务商</th><th>用量</th><th>成本</th><th>状态</th></tr>'
        + rows.map(r => {
            let usage = [];
            if (r.tokens_total) usage.push('tok ' + fmtNum(r.tokens_total));
            if (r.images) usage.push(r.images + '张');
            if (r.seconds) usage.push(r.seconds.toFixed(1) + 's');
            if (r.chars) usage.push(r.chars + '字');
            const st = r.status === 'ok' ? '✅'
              : r.status === 'failed' ? '❌' : '⚠️';
            return '<tr style="border-top:1px solid #eef2f7;">'
              + '<td style="padding:6px 0;">' + (r.ts || '').slice(5, 16) + '</td>'
              + '<td>' + (r.project || '-') + '</td>'
              + '<td>' + (r.shot || '-') + '</td>'
              + '<td>' + (r.stage || '-') + '</td>'
              + '<td>' + (r.provider || '-') + '</td>'
              + '<td class="muted">' + (usage.join(' · ') || '-') + '</td>'
              + '<td>' + fmtYuan(r.cost_yuan) + '</td>'
              + '<td>' + st + '</td></tr>';
          }).join('')
        + '</table></div>'
      : '<p class="muted">还没有调用记录</p>';

    const h = d.health || {};
    $('#usageInfo').textContent =
      '数据库 ' + (h.size_mb || 0) + ' MB · ' + (h.rows || 0) + ' 条记录';

  } catch (e) {
    $('#usageCards').innerHTML =
      '<p style="color:#e5484d;">读取失败：' + e.message + '</p>';
  }
}

'''

if JS_ANCHOR in html:
    html = html.replace(JS_ANCHOR, JS + JS_ANCHOR, 1)
    print("✅ JS 已插入")
else:
    print("⚠️ JS anchor 不匹配")

# 5. show() 里的页面列表加上 usage
old_list = "'resources','trash','users','settings'"
new_list = "'resources','trash','users','settings','usage'"
if old_list in html:
    html = html.replace(old_list, new_list, 1)
    print("✅ show() 页面列表已加 usage")
else:
    print("⚠️ 页面列表 anchor 不匹配")

io.open(P, 'w', encoding='utf-8').write(html)
print("文件: %.0f KB" % (len(html) / 1024))
