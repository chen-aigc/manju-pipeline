# -*- coding: utf-8 -*-
"""给 Web 加回收站页。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

# ---------- 1. nav 加按钮 ----------
old_nav = '''      <button data-view="resources">资源</button>'''
new_nav = '''      <button data-view="resources">资源</button>
      <button data-view="trash">回收站 <span id="trashBadge" class="muted" style="font-size:11px"></span></button>'''
assert old_nav in c
c = c.replace(old_nav, new_nav, 1)

# ---------- 2. 回收站页 ----------
settings_start = c.index('<section id="view-settings"')

trash_section = '''  <!-- ============ 回收站 ============ -->
  <section id="view-trash" class="hide">
    <div class="panel">
      <h2>回收站</h2>
      <div class="row">
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnTrashReload">刷新</button>
          <button class="ghost" id="btnTrashPurgeExpired">清理过期</button>
        </div>
        <div style="margin-left:auto;display:flex;align-items:flex-end;gap:8px;">
          <button id="btnTrashClear" style="background:#e5484d;color:#fff">清空回收站</button>
        </div>
      </div>
      <p class="muted" id="trashMeta">加载中...</p>
    </div>

    <div class="panel">
      <h3>回收站条目</h3>
      <div class="scroll-box" style="max-height:600px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>时间</th><th>操作</th><th>发起人</th><th>条目数</th>
              <th>大小</th><th>剩余天数</th><th>状态</th><th>操作</th></tr>
        </thead><tbody id="trashBody"></tbody></table>
      </div>
    </div>

    <!-- 单条详情 -->
    <div id="trashDetail" class="panel" style="display:none">
      <h3 id="trashDetailTitle">条目详情</h3>
      <div class="scroll-box" style="max-height:400px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>文件名</th><th>类型</th><th>大小</th><th>原路径</th></tr>
        </thead><tbody id="trashDetailBody"></tbody></table>
      </div>
    </div>
  </section>

'''

c = c[:settings_start] + trash_section + c[settings_start:]

# ---------- 3. show() 加分支 ----------
old_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','assets','versions','snapshots','resources','users','settings'].forEach(k => {"""
new_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','assets','versions','snapshots','resources','trash','users','settings'].forEach(k => {"""
assert old_show in c
c = c.replace(old_show, new_show, 1)

old_show2 = """  if (v === 'resources') initResources();"""
new_show2 = """  if (v === 'resources') initResources();
  if (v === 'trash') initTrash();"""
assert old_show2 in c
c = c.replace(old_show2, new_show2, 1)

# ---------- 4. JS ----------
js = '''
/* ================= 回收站 ================= */
let TRASH = { items: [] };

async function initTrash() {
  const b1 = $('#btnTrashReload');
  if (b1 && !b1.dataset.bound) { b1.dataset.bound='1'; b1.onclick = loadTrash; }
  const b2 = $('#btnTrashClear');
  if (b2 && !b2.dataset.bound) { b2.dataset.bound='1'; b2.onclick = clearTrash; }
  const b3 = $('#btnTrashPurgeExpired');
  if (b3 && !b3.dataset.bound) { b3.dataset.bound='1'; b3.onclick = purgeExpired; }
  await loadTrash();
}

async function loadTrash() {
  $('#trashMeta').textContent = '加载中...';
  try {
    const r = await fetch('/api/trash', { headers: authHeaders() });
    const d = await r.json();
    TRASH.items = d.items || [];
    const st = d.stats || {};

    $('#trashMeta').textContent =
      `${st.count || 0} 个条目　·　占用 ${st.total_mb || 0} MB　·　` +
      `保留 ${st.keep_days || 0} 天　·　可还原 ${st.restorable || 0} 个`;

    // 更新 nav 角标
    const badge = $('#trashBadge');
    if (badge) badge.textContent = st.count ? `(${st.count})` : '';

    const body = $('#trashBody');
    body.innerHTML = '';
    if (!TRASH.items.length) {
      body.innerHTML = '<tr><td colspan="8" class="muted">回收站是空的 ✅</td></tr>';
      return;
    }

    for (const it of TRASH.items) {
      const tr = document.createElement('tr');
      const isRestored = it.restored;
      const daysLeft = it.days_left ?? 0;
      const dayColor = daysLeft < 2 ? '#e5484d' : (daysLeft < 4 ? '#f5a623' : '#2f9e44');
      tr.innerHTML = `
        <td class="muted" style="font-size:11px">${(it.ts || '').slice(5, 16)}</td>
        <td style="font-size:11px">${it.op || ''}</td>
        <td class="muted" style="font-size:11px">${it.user || '-'}</td>
        <td>${(it.items || []).length}</td>
        <td>${it.total_mb || 0} MB</td>
        <td style="color:${dayColor}">${daysLeft.toFixed(1)} 天</td>
        <td>${isRestored ? '<span style="color:#2f9e44">已还原</span>' :
                          '<span style="color:#1c7ed6">可还原</span>'}</td>
        <td>
          <button class="ghost" style="padding:2px 8px;font-size:12px"
                  data-detail="${it.id}">详情</button>
          ${!isRestored ? `<button class="ghost" style="padding:2px 8px;font-size:12px"
                  data-restore="${it.id}">还原</button>` : ''}
          <button class="ghost" style="padding:2px 8px;font-size:12px;color:#e5484d"
                  data-purge="${it.id}">永久删除</button>
        </td>`;
      body.appendChild(tr);
    }

    // 绑事件
    body.querySelectorAll('button[data-detail]').forEach(btn => {
      btn.onclick = () => showTrashDetail(btn.dataset.detail);
    });
    body.querySelectorAll('button[data-restore]').forEach(btn => {
      btn.onclick = () => restoreTrash(btn.dataset.restore);
    });
    body.querySelectorAll('button[data-purge]').forEach(btn => {
      btn.onclick = () => purgeTrash(btn.dataset.purge);
    });
  } catch (e) {
    $('#trashMeta').textContent = '加载失败：' + e;
  }
}

function showTrashDetail(tid) {
  const it = TRASH.items.find(x => x.id === tid);
  if (!it) return;

  $('#trashDetail').style.display = '';
  $('#trashDetailTitle').textContent =
    `${it.id} — ${it.op} — ${(it.ts || '').replace('T', ' ')}`;

  const body = $('#trashDetailBody');
  body.innerHTML = '';
  for (const x of (it.items || [])) {
    const tr = document.createElement('tr');
    const sizeKB = Math.round((x.size || 0) / 1024);
    tr.innerHTML = `
      <td>${x.name}</td>
      <td>${x.type === 'dir' ? '📁 目录' : '📄 文件'}</td>
      <td>${sizeKB} KB</td>
      <td class="muted" style="font-size:11px">${x.orig || ''}</td>`;
    body.appendChild(tr);
  }
  $('#trashDetail').scrollIntoView({ behavior: 'smooth' });
}

async function restoreTrash(tid) {
  if (!confirm('确认把这个条目还原到原位置？\\n\\n如果原位置已有同名文件，会自动加时间戳后缀，不会覆盖。')) return;
  try {
    const r = await fetch(`/api/trash/${encodeURIComponent(tid)}/restore`, {
      method: 'POST', headers: authHeaders(),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '还原失败'); return; }
    const res = d.result || {};
    let msg = `还原完成\\n\\n成功 ${res.restored || 0} 个`;
    if (res.skipped) msg += `\\n跳过 ${res.skipped} 个`;
    alert(msg);
    loadTrash();
  } catch (e) { alert('还原失败：' + e); }
}

async function purgeTrash(tid) {
  const params = { trash_id: tid };
  const ok = await requestConfirm('trash.purge', params);
  if (!ok) return;

  try {
    const r = await fetch(
      `/api/trash/${encodeURIComponent(tid)}?confirm_token=${encodeURIComponent(CONFIRM.token)}`,
      { method: 'DELETE', headers: authHeaders() });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '删除失败'); return; }
    alert(d.msg || '已永久删除');
    loadTrash();
  } catch (e) { alert('删除失败：' + e); }
}

async function clearTrash() {
  const ok = await requestConfirm('trash.clear', { action: 'clear_all' });
  if (!ok) return;

  try {
    const r = await fetch(
      `/api/trash?confirm_token=${encodeURIComponent(CONFIRM.token)}`,
      { method: 'DELETE', headers: authHeaders() });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '清空失败'); return; }
    alert(`已清空 ${d.purged || 0} 个条目，释放 ${d.freed_mb || 0} MB`);
    loadTrash();
  } catch (e) { alert('清空失败：' + e); }
}

async function purgeExpired() {
  try {
    const r = await fetch('/api/trash/purge-expired', {
      method: 'POST', headers: authHeaders(),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '操作失败'); return; }
    alert(`清理了 ${d.purged || 0} 个过期条目，释放 ${d.freed_mb || 0} MB`);
    loadTrash();
  } catch (e) { alert('操作失败：' + e); }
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
