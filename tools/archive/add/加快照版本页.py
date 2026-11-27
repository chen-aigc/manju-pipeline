# -*- coding: utf-8 -*-
"""给 Web 加快照管理页 + 版本管理页。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

# ---------- 1. nav 加按钮 ----------
old_nav = '''      <button data-view="resources">资源</button>'''
new_nav = '''      <button data-view="versions">版本</button>
      <button data-view="snapshots">快照</button>
      <button data-view="resources">资源</button>'''
assert old_nav in c
c = c.replace(old_nav, new_nav, 1)

# ---------- 2. 快照页 + 版本页（插在 settings 前） ----------
settings_start = c.index('<section id="view-settings"')

sections = '''  <!-- ============ 快照管理 ============ -->
  <section id="view-snapshots" class="hide">
    <div class="panel">
      <h2>项目快照</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="snapProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="snapChapter"></select>
        </div>
        <div style="flex:1">
          <label>快照名</label>
          <input id="snapName" placeholder="如：16镜出完">
        </div>
        <div style="flex:1">
          <label>备注</label>
          <input id="snapNote" placeholder="可选">
        </div>
        <div style="display:flex;align-items:flex-end;">
          <button id="btnSnapCreate">创建快照</button>
        </div>
      </div>
      <p class="muted" id="snapMeta"></p>
    </div>

    <div class="panel">
      <h3>已有快照</h3>
      <div class="scroll-box" style="max-height:500px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>快照</th><th>名称</th><th>备注</th><th>集</th>
              <th>文件</th><th>图片</th><th>时间</th><th>操作</th></tr>
        </thead><tbody id="snapBody"></tbody></table>
      </div>
    </div>
  </section>

  <!-- ============ 版本管理 ============ -->
  <section id="view-versions" class="hide">
    <div class="panel">
      <h2>版本管理</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="verProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="verChapter"></select>
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnVerReload">刷新</button>
          <button class="ghost" id="btnVerArchive">归档当前剧本</button>
        </div>
      </div>
      <p class="muted" id="verMeta"></p>
    </div>

    <div class="panel">
      <h3>剧本版本</h3>
      <div class="scroll-box" style="max-height:360px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>版本</th><th>原因</th><th>来源</th><th>大小</th><th>时间</th><th>操作</th></tr>
        </thead><tbody id="verBody"></tbody></table>
      </div>
    </div>

    <div class="panel">
      <h3>镜头版本</h3>
      <p class="muted" id="shotVerMeta"></p>
      <div class="row">
        <div style="flex:0 0 180px">
          <label>镜头</label>
          <input id="shotVerId" placeholder="shot_017">
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnShotVerLoad">查看版本</button>
        </div>
      </div>
      <div class="scroll-box" style="max-height:360px;overflow:auto;margin-top:10px">
        <table class="tbl"><thead>
          <tr><th>版本</th><th>种子</th><th>提供方</th><th>大小</th><th>时间</th><th>状态</th></tr>
        </thead><tbody id="shotVerBody"></tbody></table>
      </div>
    </div>
  </section>

'''

c = c[:settings_start] + sections + c[settings_start:]

# ---------- 3. show() 加分支 ----------
old_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','resources','users','settings'].forEach(k => {"""
new_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','versions','snapshots','resources','users','settings'].forEach(k => {"""
assert old_show in c
c = c.replace(old_show, new_show, 1)

old_show2 = """  if (v === 'resources') initResources();"""
new_show2 = """  if (v === 'versions') initVersions();
  if (v === 'snapshots') initSnapshots();
  if (v === 'resources') initResources();"""
assert old_show2 in c
c = c.replace(old_show2, new_show2, 1)

# ---------- 4. JS ----------
js = '''
/* ================= 快照管理 ================= */
async function initSnapshots() {
  await fillProjectSelect('snapProject', () => initSnapshots());
  await fillChapterSelect('snapProject', 'snapChapter', loadSnapshots);
  const b1 = $('#btnSnapCreate');
  if (b1 && !b1.dataset.bound) { b1.dataset.bound = '1'; b1.onclick = createSnapshot; }
  await loadSnapshots();
}

async function loadSnapshots() {
  const proj = $('#snapProject').value;
  if (!proj) return;
  $('#snapMeta').textContent = '加载中...';
  try {
    const r = await fetch('/api/snapshots/' + encodeURIComponent(proj),
                          { headers: authHeaders() });
    const d = await r.json();
    const body = $('#snapBody');
    body.innerHTML = '';
    const snaps = d.snapshots || [];
    if (!snaps.length) {
      $('#snapMeta').textContent = '还没有快照。填名称后点「创建快照」。';
      return;
    }
    for (const s of snaps) {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-size:10px" class="muted">${s.dir}</td>
        <td><b>${s.name || ''}</b></td>
        <td class="muted" style="font-size:11px">${s.note || ''}</td>
        <td>第 ${s.chapter || 1} 集</td>
        <td style="font-size:11px">${(s.files || []).length}</td>
        <td>${s.image_count || 0}</td>
        <td class="muted" style="font-size:11px">${(s.ts || '').slice(5, 16)}</td>
        <td>
          <button class="ghost" style="padding:2px 8px;font-size:12px"
                  onclick="restoreSnapshot('${s.dir}')">还原</button>
          <button class="ghost" style="padding:2px 8px;font-size:12px;color:#e5484d"
                  onclick="deleteSnapshot('${s.dir}')">删除</button>
        </td>`;
      body.appendChild(tr);
    }
    $('#snapMeta').textContent = `共 ${snaps.length} 个快照`;
  } catch (e) {
    $('#snapMeta').textContent = '加载失败：' + e;
  }
}

async function createSnapshot() {
  const proj = $('#snapProject').value;
  const ch = $('#snapChapter').value || '1';
  const name = $('#snapName').value.trim();
  const note = $('#snapNote').value.trim();
  if (!proj) return;
  try {
    const r = await fetch('/api/snapshots/' + encodeURIComponent(proj), {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify({ chapter: Number(ch), name: name || 'snap', note }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '创建失败'); return; }
    $('#snapName').value = '';
    $('#snapNote').value = '';
    alert('快照已创建');
    loadSnapshots();
  } catch (e) { alert('创建失败：' + e); }
}

async function restoreSnapshot(dir) {
  const proj = $('#snapProject').value;
  const params = { project: proj, dir: dir };
  const ok = await requestConfirm('snapshot.restore', params);
  if (!ok) return;
  try {
    const r = await fetch(`/api/snapshots/${encodeURIComponent(proj)}/${encodeURIComponent(dir)}/restore`, {
      method: 'POST', headers: authHeaders(),
      body: JSON.stringify({ confirm_token: CONFIRM.token }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '还原失败'); return; }
    alert(d.msg || '已还原');
  } catch (e) { alert('还原失败：' + e); }
}

async function deleteSnapshot(dir) {
  const proj = $('#snapProject').value;
  const params = { project: proj, dir: dir };
  const ok = await requestConfirm('snapshot.delete', params);
  if (!ok) return;
  try {
    const r = await fetch(
      `/api/snapshots/${encodeURIComponent(proj)}/${encodeURIComponent(dir)}?confirm_token=${encodeURIComponent(CONFIRM.token)}`,
      { method: 'DELETE', headers: authHeaders() });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '删除失败'); return; }
    alert(d.msg || '已删除');
    loadSnapshots();
  } catch (e) { alert('删除失败：' + e); }
}

/* ================= 版本管理 ================= */
async function initVersions() {
  await fillProjectSelect('verProject', () => initVersions());
  await fillChapterSelect('verProject', 'verChapter', loadVersions);
  const b1 = $('#btnVerReload');
  if (b1 && !b1.dataset.bound) { b1.dataset.bound='1'; b1.onclick = loadVersions; }
  const b2 = $('#btnVerArchive');
  if (b2 && !b2.dataset.bound) { b2.dataset.bound='1'; b2.onclick = archiveScript; }
  const b3 = $('#btnShotVerLoad');
  if (b3 && !b3.dataset.bound) { b3.dataset.bound='1'; b3.onclick = loadShotVersions; }
  await loadVersions();
}

async function loadVersions() {
  const proj = $('#verProject').value;
  const ch = $('#verChapter').value || '1';
  if (!proj) return;
  $('#verMeta').textContent = '加载中...';
  try {
    const r = await fetch(`/api/versions/${encodeURIComponent(proj)}/${ch}`,
                          { headers: authHeaders() });
    const d = await r.json();
    $('#verMeta').textContent =
      `剧本版本 ${d.script_versions} 个　·　快照 ${d.snapshots} 个　·　镜头变体 ${d.shot_variant_total} 个`;

    // 剧本版本表
    const r2 = await fetch(`/api/versions/${encodeURIComponent(proj)}/${ch}/script`,
                           { headers: authHeaders() });
    const d2 = await r2.json();
    const body = $('#verBody');
    body.innerHTML = '';
    const versions = d2.versions || [];
    if (!versions.length) {
      body.innerHTML = '<tr><td colspan="6" class="muted">还没有归档版本</td></tr>';
    }
    for (const v of versions) {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-size:10px" class="muted">${(v.id || '').slice(0, 20)}</td>
        <td>${v.reason || ''}</td>
        <td class="muted" style="font-size:11px">${v.source || ''}</td>
        <td>${Math.round((v.size || 0) / 1024)} KB</td>
        <td class="muted" style="font-size:11px">${(v.ts || '').slice(5, 16)}</td>
        <td>
          <button class="ghost" style="padding:2px 8px;font-size:12px"
                  onclick="rollbackScript('${v.id}')">回滚</button>
        </td>`;
      body.appendChild(tr);
    }

    // 镜头变体统计
    const sv = d.shot_variants || {};
    const keys = Object.keys(sv);
    $('#shotVerMeta').textContent = keys.length
      ? `${keys.length} 个镜头有多个版本：${keys.slice(0, 8).join(', ')}`
      : '还没有镜头变体';
  } catch (e) {
    $('#verMeta').textContent = '加载失败：' + e;
  }
}

async function archiveScript() {
  const proj = $('#verProject').value;
  const ch = $('#verChapter').value || '1';
  const reason = prompt('归档原因（如：重做前备份）：', '手动归档');
  if (reason === null) return;
  try {
    const r = await fetch(`/api/versions/${encodeURIComponent(proj)}/${ch}/script/archive`, {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify({ reason: reason || '手动归档' }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '归档失败'); return; }
    alert('已归档');
    loadVersions();
  } catch (e) { alert('归档失败：' + e); }
}

async function rollbackScript(versionId) {
  const proj = $('#verProject').value;
  const ch = $('#verChapter').value || '1';
  const params = { project: proj, version: versionId };
  const ok = await requestConfirm('script.rollback', params);
  if (!ok) return;
  try {
    const r = await fetch(
      `/api/versions/${encodeURIComponent(proj)}/${ch}/script/${encodeURIComponent(versionId)}/rollback`,
      {
        method: 'POST',
        headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
        body: JSON.stringify({ confirm_token: CONFIRM.token }),
      });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '回滚失败'); return; }
    alert(d.msg || '已回滚');
    loadVersions();
  } catch (e) { alert('回滚失败：' + e); }
}

async function loadShotVersions() {
  const proj = $('#verProject').value;
  const ch = $('#verChapter').value || '1';
  const shotId = $('#shotVerId').value.trim();
  if (!shotId) { alert('请输入镜头名，如 shot_017'); return; }
  try {
    const r = await fetch(
      `/api/versions/${encodeURIComponent(proj)}/${ch}/shots/${encodeURIComponent(shotId)}`,
      { headers: authHeaders() });
    const d = await r.json();
    const body = $('#shotVerBody');
    body.innerHTML = '';
    const versions = d.versions || [];
    if (!versions.length) {
      body.innerHTML = '<tr><td colspan="6" class="muted">该镜头没有版本记录</td></tr>';
      return;
    }
    for (const v of versions) {
      const isChosen = d.chosen === v.version;
      const tr = document.createElement('tr');
      if (isChosen) tr.style.background = '#f0f9ff';
      tr.innerHTML = `
        <td><b>${v.version}</b>${isChosen ? ' ✓ 选用' : ''}</td>
        <td>${v.seed ?? '-'}</td>
        <td class="muted" style="font-size:11px">${v.provider || ''}</td>
        <td>${Math.round((v.size || 0) / 1024)} KB</td>
        <td class="muted" style="font-size:11px">${(v.ts || '').slice(5, 16)}</td>
        <td>${isChosen ? '当前' : `<button class="ghost" style="padding:2px 8px;font-size:12px"
             onclick="chooseShotVersion('${shotId}','${v.version}')">选用</button>`}</td>`;
      body.appendChild(tr);
    }
  } catch (e) { alert('加载失败：' + e); }
}

async function chooseShotVersion(shotId, version) {
  const proj = $('#verProject').value;
  const ch = $('#verChapter').value || '1';
  try {
    const r = await fetch(
      `/api/versions/${encodeURIComponent(proj)}/${ch}/shots/${encodeURIComponent(shotId)}/choose`,
      {
        method: 'POST',
        headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
        body: JSON.stringify({ version: version }),
      });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '选用失败'); return; }
    alert(d.msg || '已选用');
    loadShotVersions();
  } catch (e) { alert('选用失败：' + e); }
}

/* 通用：填项目下拉 */
async function fillProjectSelect(selId, onChange) {
  const sel = $(selId);
  if (!sel) return;
  if (sel.options.length) return;
  try {
    const r = await fetch('/api/projects', { headers: authHeaders() });
    const d = await r.json();
    const list = d.projects || d || [];
    for (const p of list) {
      const name = typeof p === 'string' ? p : (p.name || p);
      sel.add(new Option(name, name));
    }
    if (onChange) sel.addEventListener('change', onChange);
  } catch (e) { console.warn(e); }
}

'''

marker = '/* ================= 通用确认弹窗 ================= */'
assert marker in c
c = c.replace(marker, js + marker, 1)

io.open(HTML, 'w', encoding='utf-8').write(c)
print('已修改 index.html')
print('  原长度: %d' % orig)
print('  新长度: %d' % len(c))
print('  新增: %d 字符' % (len(c) - orig))
