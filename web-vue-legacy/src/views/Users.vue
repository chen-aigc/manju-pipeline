<script setup>
// 用户管理（从 legacy 迁移，仅 admin 可见）：列表 + 新建 + 改角色 + 改密码 + 删除。
// 权限：后端 /api/users 会按当前 token 的角色拒绝；前端只在 admin 时显示导航项。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const list = ref([])
const msg = ref('')
const newUser = ref({ name: '', password: '', role: 'operator', display: '' })

const ROLES = [
  ['admin', '管理员：全部权限'],
  ['operator', '操作员：跑任务、改配置、管素材'],
  ['viewer', '观察者：只读'],
  ['guest', '访客：仅健康检查'],
]

async function load() {
  msg.value = ''
  try {
    const d = await api.users()
    list.value = d.users || []
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

async function createUser() {
  const u = newUser.value
  if (!u.name || !u.password) {
    msg.value = '用户名和密码都要填'
    return
  }
  try {
    await api.createUser(u)
    msg.value = '已创建 ' + u.name
    newUser.value = { name: '', password: '', role: 'operator', display: '' }
    await load()
  } catch (e) {
    msg.value = '创建失败：' + e.message
  }
}

async function setRole(name, role) {
  try {
    await api.patchUser(name, { role })
    msg.value = '已改角色：' + name + ' → ' + role
    await load()
  } catch (e) {
    msg.value = '改角色失败：' + e.message
  }
}

async function changePassword(name) {
  const pw = window.prompt(`给 ${name} 设新密码（至少 6 位）`)
  if (!pw) return
  try {
    await api.setUserPassword(name, pw)
    msg.value = '密码已更新，需要对方重新登录'
  } catch (e) {
    msg.value = '改密码失败：' + e.message
  }
}

async function removeUser(name) {
  if (!window.confirm(`删除用户 ${name}？`)) return
  try {
    await api.deleteUser(name)
    msg.value = '已删除 ' + name
    await load()
  } catch (e) {
    msg.value = '删除失败：' + e.message
  }
}

onMounted(load)
</script>

<template>
  <section id="view-users">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">用户管理</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
      </div>
      <p class="muted">{{ msg || '只有 admin 能进这一页；改角色/密码立即生效。' }}</p>
      <table v-if="list.length" class="tbl">
        <thead><tr><th>用户名</th><th>显示名</th><th>角色</th><th>状态</th><th>创建</th><th>最后登录</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="u in list" :key="u.name">
            <td><b>{{ u.name }}</b></td>
            <td>{{ u.display || '' }}</td>
            <td>
              <select :value="u.role" @change="setRole(u.name, $event.target.value)">
                <option v-for="[v, label] in ROLES" :key="v" :value="v">{{ v }}（{{ label.split('：')[0] }}）</option>
              </select>
            </td>
            <td>{{ u.disabled ? '禁用' : (u.must_change ? '需改密' : '正常') }}</td>
            <td class="muted">{{ (u.created_at || '').replace('T', ' ') }}</td>
            <td class="muted">{{ (u.last_login || '').replace('T', ' ') || '—' }}</td>
            <td>
              <button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="changePassword(u.name)">改密码</button>
              <button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="removeUser(u.name)">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">没有用户</p>
    </div>

    <div class="panel">
      <h2>新建用户</h2>
      <div class="row">
        <div style="flex: 0 0 160px">
          <label>用户名</label>
          <input v-model="newUser.name" placeholder="例如 op2">
        </div>
        <div style="flex: 0 0 180px">
          <label>显示名</label>
          <input v-model="newUser.display" placeholder="可选">
        </div>
        <div style="flex: 0 0 200px">
          <label>密码</label>
          <input v-model="newUser.password" type="password" autocomplete="new-password">
        </div>
        <div style="flex: 0 0 220px">
          <label>角色</label>
          <select v-model="newUser.role">
            <option v-for="[v, label] in ROLES" :key="v" :value="v">{{ v }} —— {{ label }}</option>
          </select>
        </div>
        <div style="display: flex; align-items: flex-end">
          <button @click="createUser">创建</button>
        </div>
      </div>
    </div>
  </section>
</template>
