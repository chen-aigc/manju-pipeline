<script setup>
// 用户（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-users">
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
</template>
