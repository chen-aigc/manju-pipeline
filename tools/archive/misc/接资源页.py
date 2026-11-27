# -*- coding: utf-8 -*-
"""给 Web 前端加资源管理页 + 通用确认弹窗。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

# ---------- 1. nav 加按钮 ----------
old_nav = '''      <button data-view="story">剧情状态</button>'''
new_nav = '''      <button data-view="resources">资源</button>
      <button data-view="story">剧情状态</button>'''
assert old_nav in c
c = c.replace(old_nav, new_nav, 1)

# ---------- 2. 加通用确认弹窗（插在登录遮罩后） ----------
anchor = '  <!-- ============ 首页 ============ -->'
if anchor not in c:
    anchor = '<section id="view-home"'
    anchor = c.rfind('\n', 0, c.find(anchor)) + 1
    confirm_modal = ''
else:
    confirm_modal = ''

confirm_modal = '''
  <!-- ============ 通用确认弹窗 ============ -->
  <div id="confirmModal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);
       z-index:10000;align-items:center;justify-content:center">
    <div class="panel" style="width:520px;padding:24px;max-height:80vh;overflow:auto">
      <h2 style="margin-top:0;color:#e5484d" id="confirmTitle">确认操作</h2>
      <div id="confirmWarn" style="background:#fff5f5;border-left:4px solid #e5484d;
           padding:12px;margin:14px 0;font-size:13px;white-space:pre-wrap"></div>
      <div id="confirmPreview" style="margin:14px 0"></div>
      <div style="margin:16px 0">
        <label style="font-size:13px">请输入 <b id="confirmKeyword"></b> 确认：</label>
        <input id="confirmInput" style="width:100%;margin-top:6px">
      </div>
      <div style="display:flex;gap:10px;justify-content:flex-end">
        <button class="ghost" id="btnConfirmCancel">取消</button>
        <button id="btnConfirmOk" style="background:#e5484d;color:#fff">确认删除</button>
      </div>
    </div>
  </div>

'''

# 插在 body 内第一个 section 前
first_section = c.find('<section id="view-')
c = c[:first_section] + confirm_modal + c[first_section:]

# ---------- 3. 资源管理页 ----------
settings_start = c.index('<section id="view-settings"')

resources_section = '''  <!-- ============ 资源管理 ============ -->
  <section id="view-resources" class="hide">
    <div class="panel">
      <h2>资源管理</h2>
      <div class="row">
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnResScan">重新扫描</button>
        </div>
        <div style="margin-left:auto;display:flex;align-items:flex-end;gap:8px;">
          <span class="muted" style="font-size:12px">清理等级</span>
          <select id="resSafety">
            <option value="safe">safe（临时文件/空目录）</option>
            <option value="normal" selected>normal（+旧日志/废测试项目）</option>
            <option value="aggressive">aggressive（+旧变体/旧快照）</option>
          </select>
          <button class="ghost" id="btnResPreview">预览</button>
          <button id="btnResClean" style="background:#e5484d;color:#fff">清理</button>
        </div>
      </div>
      <p class="muted" id="resMeta">扫描中...</p>
    </div>

    <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="panel">
        <h3 style="margin-top:0">可清理项</h3>
        <p class="muted" id="resCleanMeta"></p>
        <div class="scroll-box" style="max-height:360px;overflow:auto">
          <table class="tbl"><thead>
            <tr><th>类型</th><th>路径</th><th>大小</th><th>说明</th></tr>
          </thead><tbody id="resCleanBody"></tbody></table>
        </div>
      </div>
      <div class="panel">
        <h3 style="margin-top:0">目录占用</h3>
        <div class="scroll-box" style="max-height:400px;overflow:auto">
          <table class="tbl"><thead>
            <tr><th>目录</th><th>大小</th><th>空闲天数</th></tr>
          </thead><tbody id="resDirBody"></tbody></table>
        </div>
      </div>
    </div>

    <div class="panel">
      <h3>清理策略</h3>
      <div class="row" id="resPolicyRow"></div>
    </div>
  </section>

'''

c = c[:settings_start] + resources_section + c[settings_start:]

# ---------- 4. show() 加分支 ----------
old_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','users','settings'].forEach(k => {"""
new_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','resources','users','settings'].forEach(k => {"""
assert old_show in c
c = c.replace(old_show, new_show, 1)

old_show2 = """  if (v === 'users') initUsers();"""
new_show2 = """  if (v === 'resources') initResources();
  if (v === 'users') initUsers();"""
assert old_show2 in c
c = c.replace(old_show2, new_show2, 1)

# ---------- 5. JS ----------
js = '''
/* ================= 通用确认弹窗 ================= */
let CONFIRM = { resolve: null, token: null, op: null, params: null };

async function requestConfirm(op, params, opts) {
  """返回 Promise，用户确认后 resolve(true)，取消 resolve(false)"""
  opts = opts || {};
  // 1. 申请 token
  let r;
  try {
    r = await fetch('/api/confirm/request', {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify({ op: op, params: params }),
    });
  } catch (e) { alert('申请确认失败：' + e); return false; }

  const d = await r.json();
  if (!r.ok) { alert(d.detail || '申请确认失败'); return false; }

  // 2. 显示弹窗
  CONFIRM.token = d.token;
  CONFIRM.op = op;
  CONFIRM.params = params;

  $('#confirmTitle').textContent = '⚠️ ' + (d.name || op);
  $('#confirmWarn').textContent = d.warning || '';
  $('#confirmKeyword').textContent = opts.keyword || '';

  let pv = '';
  if (d.preview) {
    if (d.preview.freed_mb) pv += `<div>将释放：<b>${d.preview.freed_mb} MB</b></div>`;
    if (d.preview.affected_count) pv += `<div>影响条目：<b>${d.preview.affected_count}</b> 个</div>`;
    if (d.preview.summary) pv += `<div class="muted" style="margin-top:6px">${d.preview.summary}</div>`;
    if (d.preview.sample && d.preview.sample.length) {
      pv += `<div class="muted" style="font-size:11px;margin-top:8px">前 ${d.preview.sample.length} 项：</div><ul style="font-size:11px;margin:4px 0">`;
      for (const s of d.preview.sample) pv += `<li>${s}</li>`;
      pv += `</ul>`;
    }
  }
  $('#confirmPreview').innerHTML = pv;
  $('#confirmInput').value = '';
  $('#confirmModal').style.display = 'flex';
  setTimeout(() => document.getElementById('confirmInput')?.focus(), 100);

  return new Promise((resolve) => { CONFIRM.resolve = resolve; });
}

function closeConfirm(val) {
  $('#confirmModal').style.display = 'none';
  if (CONFIRM.resolve) CONFIRM.resolve(val);
  CONFIRM.resolve = null;
}

async function doConfirmOk() {
  if (!$('#confirmKeyword').textContent) {
    const ok = confirm('确认执行此危险操作？');
    if (!ok) { closeConfirm(false); return; }
  }
  $('#confirmModal').style.display = 'none';
  if (CONFIRM.resolve) CONFIRM.resolve(true);
  CONFIRM.resolve = null;
}

/* ================= 资源管理 ================= */
let RES = { data: null };

async function initResources() {
  const b1 = $('#btnResScan'); if (b1 && !b1.dataset.bound) { b1.dataset.bound='1'; b1.onclick = loadResources; }
  const b2 = $('#btnResPreview'); if (b2 && !b2.dataset.bound) { b2.dataset.bound='1'; b2.onclick = previewClean; }
  const b3 = $('#btnResClean'); if (b3 && !b3.dataset.bound) { b3.dataset.bound='1'; b3.onclick = doClean; }
  await loadResources();
}

async function loadResources() {
  $('#resMeta').textContent = '扫描中（可能需要几十秒）...';
  try {
    const r = await fetch('/api/resources', { headers: authHeaders() });
    const d = await r.json();
    RES.data = d;

    $('#resMeta').textContent =
      `可清理 ${d.total_mb} MB　·　配额告警 ${(d.quota_alerts||[]).length} 条`;

    // 可清理项表
    const body = $('#resCleanBody');
    body.innerHTML = '';
    const entries = d.entries || [];
    for (const e of entries) {
      const tr = document.createElement('tr');
      const color = e.safe === 'safe' ? '#2f9e44' : (e.safe === 'normal' ? '#f5a623' : '#e5484d');
      tr.innerHTML = `<td><span style="color:${color};font-size:11px">${e.kind}</span></td>
        <td style="font-size:11px;max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"
            title="${e.path}">${e.path.split('\\\\').pop()}</td>
        <td>${e.size_mb} MB</td>
        <td class="muted" style="font-size:11px">${e.reason}</td>`;
      body.appendChild(tr);
    }
    $('#resCleanMeta').textContent =
      entries.length ? `${entries.length} 项，共 ${d.total_mb} MB` : '没有可清理项 ✅';

    // 目录表
    const db = $('#resDirBody');
    db.innerHTML = '';
    for (const x of (d.dirs || [])) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<td>${x.name}</td><td>${x.size_mb} MB</td>
        <td class="muted">${x.age_days ?? '-'}</td>`;
      db.appendChild(tr);
    }

    // 策略
    const pr = $('#resPolicyRow');
    if (d.policy) {
      pr.innerHTML = Object.entries(d.policy).map(([k, v]) =>
        `<div style="flex:0 0 200px"><label style="font-size:11px">${k}</label>
         <input data-policy="${k}" value="${v}" style="width:100%"></div>`
      ).join('') + `<div style="display:flex;align-items:flex-end">
        <button class="ghost" onclick="savePolicy()">保存策略</button></div>`;
    }
  } catch (e) {
    $('#resMeta').textContent = '扫描失败：' + e;
  }
}

async function previewClean() {
  const safety = $('#resSafety').value;
  try {
    const r = await fetch('/api/resources/cleanup', {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify({ dry_run: true, max_safety: safety }),
    });
    const d = await r.json();
    alert(`预览（${safety}）\\n\\n将删除 ${d.removed_count} 项\\n释放 ${d.freed_mb} MB`);
  } catch (e) { alert('预览失败：' + e); }
}

async function doClean() {
  const safety = $('#resSafety').value;
  const params = { max_safety: safety, kinds: null };

  // 走确认弹窗
  const ok = await requestConfirm('resource.cleanup', params);
  if (!ok) return;

  try {
    const r = await fetch('/api/resources/cleanup', {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify({
        dry_run: false, max_safety: safety, confirm_token: CONFIRM.token,
      }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '清理失败'); return; }
    alert(`清理完成\\n\\n删除 ${d.removed_count} 项\\n释放 ${d.freed_mb} MB`);
    loadResources();
  } catch (e) { alert('清理失败：' + e); }
}

async function savePolicy() {
  const inputs = document.querySelectorAll('[data-policy]');
  const policy = {};
  for (const inp of inputs) {
    const k = inp.dataset.policy;
    const v = inp.value;
    policy[k] = isNaN(v) ? v : Number(v);
  }
  try {
    const r = await fetch('/api/resources/policy', {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify(policy),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '保存失败'); return; }
    alert('策略已保存');
    loadResources();
  } catch (e) { alert('保存失败：' + e); }
}

/* 绑定确认弹窗按钮 */
document.addEventListener('DOMContentLoaded', () => {
  const b1 = $('#btnConfirmOk'); if (b1) b1.onclick = doConfirmOk;
  const b2 = $('#btnConfirmCancel'); if (b2) b2.onclick = () => closeConfirm(false);
  const ci = $('#confirmInput');
  if (ci) ci.onkeydown = (e) => { if (e.key === 'Enter') doConfirmOk(); };
});

'''

marker = '/* ================= 登录与用户管理 ================= */'
assert marker in c, "JS 标记未找到"
c = c.replace(marker, js + marker, 1)

io.open(HTML, 'w', encoding='utf-8').write(c)
print('已修改 index.html')
print('  原长度: %d' % orig)
print('  新长度: %d' % len(c))
print('  新增: %d 字符' % (len(c) - orig))
