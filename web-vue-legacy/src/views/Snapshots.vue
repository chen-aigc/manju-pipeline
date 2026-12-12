<script setup>
// 快照（从 legacy 迁移）：项目级快照列表 + 新建 / 恢复 / 删除。
// 快照 = 整个 chapter 目录的拷贝（state/script/图片等），用来「跑之前的存档」。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const list = ref([])
const msg = ref('')

const projectName = (p) => (typeof p === 'string' ? p : p.name || '')

async function loadProjects() {
  try {
    const p = await api.projects()
    projects.value = Array.isArray(p) ? p : p.projects || []
    if (projects.value.length) name.value = projectName(projects.value[0])
  } catch (e) {
    msg.value = '读取项目失败：' + e.message
  }
}

async function load() {
  if (!name.value) return
  msg.value = ''
  try {
    const d = await api.snapshots(name.value)
    list.value = d.snapshots || []
  } catch (e) {
    msg.value = '读取快照失败：' + e.message
    list.value = []
  }
}

async function create() {
  const note = window.prompt('快照备注（可留空）', '')
  if (note === null) return
  try {
    await api.createSnapshot(name.value, { note })
    msg.value = '已创建快照'
    await load()
  } catch (e) {
    msg.value = '创建失败：' + e.message
  }
}

async function restore(dir) {
  if (!window.confirm(`恢复到快照 ${dir}？当前目录会被覆盖（先自动备份）。`)) return
  try {
    await api.restoreSnapshot(name.value, dir)
    msg.value = '已恢复'
  } catch (e) {
    msg.value = '恢复失败：' + e.message
  }
}

async function remove(dir) {
  if (!window.confirm(`删除快照 ${dir}？`)) return
  try {
    await api.deleteSnapshot(name.value, dir)
    msg.value = '已删除'
    await load()
  } catch (e) {
    msg.value = '删除失败：' + e.message
  }
}

onMounted(async () => {
  await loadProjects()
  await load()
})
</script>

<template>
  <section id="view-snapshots">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">快照管理</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
        <button class="ghost" style="margin-left: 8px" @click="create">新建快照</button>
      </div>
      <div class="row">
        <div style="flex: 0 0 220px">
          <label>项目</label>
          <select v-model="name" @change="load">
            <option v-for="p in projects" :key="projectName(p)" :value="projectName(p)">{{ projectName(p) }}</option>
          </select>
        </div>
      </div>
      <p class="muted">{{ msg || '快照保存的是某一时刻的整集状态；恢复前会再备份一次当前状态。' }}</p>
      <table v-if="list.length" class="tbl">
        <thead><tr><th>名称</th><th>集</th><th>时间</th><th>文件数</th><th>包含</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="s in list" :key="s.dir || s.name">
            <td>{{ s.name }}</td>
            <td>{{ s.chapter }}</td>
            <td class="muted">{{ (s.ts || '').replace('T', ' ') }}</td>
            <td>{{ (s.files || []).length }}</td>
            <td class="muted">{{ (s.files || []).join(', ') }}</td>
            <td>
              <button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="restore(s.dir)">恢复</button>
              <button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="remove(s.dir)">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">还没有快照</p>
    </div>
  </section>
</template>
