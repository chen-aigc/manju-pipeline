# -*- coding: utf-8 -*-
"""给前端加登录页和用户管理。

1. 登录遮罩（鉴权开启时显示）
2. 顶栏显示当前用户
3. 用户管理页（仅 admin）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

# ---------- 1. nav 加用户相关 ----------
old_nav = '''      <button class="icon" id="btnTheme" title="切换深色/浅色">🌙</button>'''
new_nav = '''      <button data-view="users" id="navUsers" class="hide">用户</button>
      <span id="navUser" class="muted" style="margin-left:10px;font-size:13px"></span>
      <button class="icon" id="btnLogout" title="退出登录" style="display:none">🚪</button>
      <button class="icon" id="btnTheme" title="切换深色/浅色">🌙</button>'''
assert old_nav in c, "nav 未找到"
c = c.replace(old_nav, new_nav, 1)

# ---------- 2. 登录遮罩 + 用户管理页（插在 body 开头和 view-settings 前） ----------
body_start = c.find('<nav>')
if body_start < 0:
    body_start = c.find('<body')
body_start = c.find('>', body_start) + 1

login_overlay = '''
  <!-- ============ 登录遮罩 ============ -->
  <div id="loginOverlay" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.55);
       z-index:9999;align-items:center;justify-content:center">
    <div class="panel" style="width:340px;padding:26px">
      <h2 style="margin-top:0">登录</h2>
      <div style="margin-bottom:12px">
        <label>用户名</label>
        <input id="loginUser" style="width:100%" autocomplete="username">
      </div>
      <div style="margin-bottom:16px">
        <label>密码</label>
        <input id="loginPass" type="password" style="width:100%"
               autocomplete="current-password">
      </div>
      <div id="loginErr" style="color:#e5484d;font-size:13px;min-height:20px"></div>
      <button id="btnLogin" style="width:100%">登录</button>
      <p class="muted" style="font-size:11px;margin-top:12px">
        首次运行请查看启动时的控制台输出，里面有默认管理员密码。
      </p>
    </div>
  </div>

'''

c = c[:body_start] + login_overlay + c[body_start:]

# ---------- 3. 用户管理页（插在 view-settings 前） ----------
settings_start = c.index('<section id="view-settings"')

users_section = '''  <!-- ============ 用户管理（仅 admin） ============ -->
  <section id="view-users" class="hide">
    <div class="panel">
      <h2>用户管理</h2>
      <div class="row">
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnUsersReload">刷新</button>
        </div>
        <div style="margin-left:auto;display:flex;align-items:flex-end;gap:8px;">
          <label style="display:flex;align-items:center;gap:6px;">
            <input type="checkbox" id="authEnabled"> 启用鉴权
          </label>
          <button class="ghost" id="btnAuthToggle">应用</button>
        </div>
      </div>
      <p class="muted" id="usersMeta"></p>
      <div class="scroll-box" style="max-height:400px;overflow:auto;margin-top:10px;">
        <table class="tbl"><thead>
          <tr><th>用户名</th><th>显示名</th><th>角色</th>
              <th>状态</th><th>最后登录</th><th>操作</th></tr>
        </thead><tbody id="usersBody"></tbody></table>
      </div>
    </div>

    <div class="panel">
      <h3>新建用户</h3>
      <div class="row">
        <div style="flex:0 0 140px"><label>用户名</label><input id="newUserName"></div>
        <div style="flex:0 0 160px"><label>密码</label><input id="newUserPass" type="password"></div>
        <div style="flex:0 0 140px"><label>显示名</label><input id="newUserDisplay"></div>
        <div style="flex:0 0 130px"><label>角色</label>
          <select id="newUserRole">
            <option value="viewer">viewer 只读</option>
            <option value="operator">operator 操作员</option>
            <option value="admin">admin 管理员</option>
          </select>
        </div>
        <div style="display:flex;align-items:flex-end;">
          <button id="btnNewUser">创建</button>
        </div>
      </div>
    </div>

    <div class="panel">
      <h3>权限矩阵</h3>
      <div class="scroll-box" style="max-height:400px;overflow:auto">
        <table class="tbl" id="permTable"></table>
      </div>
    </div>
  </section>

'''

c = c[:settings_start] + users_section + c[settings_start:]

# ---------- 4. show() 加分支 ----------
old_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','settings'].forEach(k => {"""
new_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','users','settings'].forEach(k => {"""
assert old_show in c, "show() 列表未找到"
c = c.replace(old_show, new_show, 1)

old_show2 = """  if (v === 'settings') loadSettings();"""
new_show2 = """  if (v === 'users') initUsers();
  if (v === 'settings') loadSettings();"""
assert old_show2 in c, "show() 分支未找到"
c = c.replace(old_show2, new_show2, 1)

# ---------- 5. JS ----------
js = '''
/* ================= 登录与用户管理 ================= */
const AUTH = {
  token: localStorage.getItem('manju_token') || '',
  user: null,
  enabled: false,
};

function authHeaders() {
  const h = { 'Content-Type': 'application/json' };
  if (AUTH.token) h['Authorization'] = 'Bearer ' + AUTH.token;
  return h;
}

async function checkAuth() {
  try {
    const r = await fetch('/api/auth/status');
    const d = await r.json();
    AUTH.enabled = !!d.enabled;
    if (!AUTH.enabled) {
      // 本地单机模式：不需要登录
      $('#loginOverlay').style.display = 'none';
      $('#btnLogout').style.display = 'none';
      $('#navUser').textContent = '（本机）';
      return true;
    }
    if (!AUTH.token) { showLogin(); return false; }
    // 验证 token
    const me = await fetch('/api/auth/me', { headers: authHeaders() });
    if (!me.ok) {
      AUTH.token = '';
      localStorage.removeItem('manju_token');
      showLogin();
      return false;
    }
    AUTH.user = await me.json();
    applyUserUI();
    $('#loginOverlay').style.display = 'none';
    return true;
  } catch (e) {
    console.warn('auth check failed', e);
    return true;   // 出错时放行，避免完全无法使用
  }
}

function showLogin() {
  $('#loginOverlay').style.display = 'flex';
  setTimeout(() => $('#loginUser')?.focus(), 100);
}

async function doLogin() {
  const u = $('#loginUser').value.trim();
  const p = $('#loginPass').value;
  if (!u || !p) { $('#loginErr').textContent = '请填写用户名和密码'; return; }
  $('#loginErr').textContent = '';
  try {
    const r = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: u, password: p }),
    });
    const d = await r.json();
    if (!r.ok) { $('#loginErr').textContent = d.detail || '登录失败'; return; }
    AUTH.token = d.token;
    AUTH.user = d.user;
    localStorage.setItem('manju_token', d.token);
    applyUserUI();
    $('#loginOverlay').style.display = 'none';
    $('#loginPass').value = '';
    // 刷新当前页
    show(VIEW || 'home');
  } catch (e) {
    $('#loginErr').textContent = '出错：' + e;
  }
}

async function doLogout() {
  try { await fetch('/api/auth/logout', { method: 'POST', headers: authHeaders() }); } catch (e) {}
  AUTH.token = '';
  AUTH.user = null;
  localStorage.removeItem('manju_token');
  location.reload();
}

function applyUserUI() {
  const u = AUTH.user;
  if (!u) return;
  $('#navUser').textContent = `${u.display || u.name}（${u.role}）`;
  $('#btnLogout').style.display = '';
  // 用户管理页仅 admin 可见
  const isAdmin = u.role === 'admin';
  $('#navUsers').classList.toggle('hide', !isAdmin);
}

/* ================= 用户管理页 ================= */
async function initUsers() {
  if (!AUTH.user || AUTH.user.role !== 'admin') {
    alert('只有管理员可以访问用户管理');
    show('home');
    return;
  }
  await loadUsers();
  await loadPermMatrix();
  // 鉴权开关状态
  try {
    const r = await fetch('/api/auth/status');
    const d = await r.json();
    $('#authEnabled').checked = !!d.enabled;
  } catch (e) {}
}

async function loadUsers() {
  try {
    const r = await fetch('/api/users', { headers: authHeaders() });
    if (!r.ok) {
      $('#usersMeta').textContent = '无权限或加载失败';
      return;
    }
    const d = await r.json();
    const body = $('#usersBody');
    body.innerHTML = '';
    const users = d.users || [];
    for (const u of users) {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><b>${u.name}</b></td>
        <td>${u.display || ''}</td>
        <td>${u.role}</td>
        <td>${u.disabled ? '<span style="color:#e5484d">已禁用</span>' : '正常'}</td>
        <td class="muted" style="font-size:11px">${u.last_login || '-'}</td>
        <td>
          <button class="ghost" style="padding:2px 8px;font-size:12px"
                  onclick="editUserRole('${u.name}')">改角色</button>
          <button class="ghost" style="padding:2px 8px;font-size:12px"
                  onclick="resetUserPassword('${u.name}')">改密码</button>
          ${u.name !== 'admin' ? `<button class="ghost" style="padding:2px 8px;font-size:12px;color:#e5484d"
                  onclick="deleteUser('${u.name}')">删除</button>` : ''}
        </td>`;
      body.appendChild(tr);
    }
    $('#usersMeta').textContent = `共 ${users.length} 个用户`;
  } catch (e) {
    $('#usersMeta').textContent = '加载失败：' + e;
  }
}

async function editUserRole(name) {
  const role = prompt(`把 ${name} 的角色改为（admin/operator/viewer）：`);
  if (!role) return;
  try {
    const r = await fetch('/api/users/' + encodeURIComponent(name), {
      method: 'PATCH',
      headers: authHeaders(),
      body: JSON.stringify({ role: role.trim() }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '失败'); return; }
    loadUsers();
  } catch (e) { alert('出错：' + e); }
}

async function resetUserPassword(name) {
  const pw = prompt(`给 ${name} 设置新密码（至少 6 位）：`);
  if (!pw) return;
  try {
    const r = await fetch('/api/users/' + encodeURIComponent(name) + '/password', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ new_password: pw }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '失败'); return; }
    alert('密码已修改');
  } catch (e) { alert('出错：' + e); }
}

async function deleteUser(name) {
  if (!confirm(`确定删除用户 ${name}？`)) return;
  try {
    const r = await fetch('/api/users/' + encodeURIComponent(name), {
      method: 'DELETE', headers: authHeaders(),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '失败'); return; }
    loadUsers();
  } catch (e) { alert('出错：' + e); }
}

async function createUser() {
  const name = $('#newUserName').value.trim();
  const pass = $('#newUserPass').value;
  const disp = $('#newUserDisplay').value.trim();
  const role = $('#newUserRole').value;
  if (!name || !pass) { alert('用户名和密码必填'); return; }
  try {
    const r = await fetch('/api/users', {
      method: 'POST', headers: authHeaders(),
      body: JSON.stringify({ username: name, password: pass,
                             display: disp, role: role }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '失败'); return; }
    $('#newUserName').value = '';
    $('#newUserPass').value = '';
    $('#newUserDisplay').value = '';
    loadUsers();
  } catch (e) { alert('出错：' + e); }
}

async function loadPermMatrix() {
  try {
    const r = await fetch('/api/auth/permissions', { headers: authHeaders() });
    const d = await r.json();
    const roles = d.roles || [];
    const matrix = d.matrix || {};
    let h = '<thead><tr><th>权限</th>';
    for (const rl of roles) h += `<th>${rl.name}</th>`;
    h += '</tr></thead><tbody>';
    for (const perm of Object.keys(matrix).sort()) {
      h += `<tr><td>${perm}</td>`;
      for (const rl of roles) {
        const ok = (matrix[perm] || []).includes(rl.name);
        h += `<td style="text-align:center">${ok ? '✓' : '·'}</td>`;
      }
      h += '</tr>';
    }
    h += '</tbody>';
    $('#permTable').innerHTML = h;
  } catch (e) {}
}

async function toggleAuthEnabled() {
  const on = $('#authEnabled').checked;
  try {
    const r = await fetch('/api/auth/enabled', {
      method: 'POST', headers: authHeaders(),
      body: JSON.stringify({ enabled: on }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '失败'); return; }
    alert(on ? '已启用鉴权（需要重新登录）' : '已关闭鉴权（本机模式）');
    if (on) setTimeout(() => location.reload(), 800);
  } catch (e) { alert('出错：' + e); }
}

/* 包装 fetch：自动带 token，401 时弹登录 */
const _origFetch = window.fetch;
window.fetch = async function(url, opts) {
  opts = opts || {};
  if (AUTH.token && !opts.headers?.Authorization) {
    opts.headers = Object.assign({}, opts.headers || {}, {
      Authorization: 'Bearer ' + AUTH.token,
    });
  }
  const resp = await _origFetch(url, opts);
  if (resp.status === 401 && AUTH.enabled) {
    try {
      const d = await resp.clone().json();
      if (d.need_login) showLogin();
    } catch (e) {}
  }
  return resp;
};

/* 绑定 */
document.addEventListener('DOMContentLoaded', async () => {
  const b1 = $('#btnLogin'); if (b1) b1.onclick = doLogin;
  const pu = $('#loginPass');
  if (pu) pu.onkeydown = (e) => { if (e.key === 'Enter') doLogin(); };
  const b2 = $('#btnLogout'); if (b2) b2.onclick = doLogout;
  const b3 = $('#btnUsersReload'); if (b3) b3.onclick = loadUsers;
  const b4 = $('#btnNewUser'); if (b4) b4.onclick = createUser;
  const b5 = $('#btnAuthToggle'); if (b5) b5.onclick = toggleAuthEnabled;

  await checkAuth();
});

'''

marker = '/* ================= GPU / 成本 / 告警 ================= */'
assert marker in c, "JS 标记未找到"
c = c.replace(marker, js + marker, 1)

io.open(HTML, 'w', encoding='utf-8').write(c)
print('已修改 index.html')
print('  原长度: %d' % orig)
print('  新长度: %d' % len(c))
print('  新增: %d 字符' % (len(c) - orig))
