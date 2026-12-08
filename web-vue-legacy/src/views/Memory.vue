<script setup>
// 记忆库（从 legacy 迁移）：角色 / 道具 / 世界观 / 剧情摘要。
// 改这里等于改「这个角色在整部片子里长什么样」，跨镜一致性靠它。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const data = ref(null)
const msg = ref('')

const projectName = (p) => (typeof p === 'string' ? p : p.name || '')
const rows = (obj) => Object.entries(obj || {}).map(([k, v]) => ({ key: k, ...(v || {}) }))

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
    data.value = await api.memory(name.value)
  } catch (e) {
    msg.value = '读取失败：' + e.message
    data.value = null
  }
}

onMounted(async () => {
  await loadProjects()
  await load()
})
</script>

<template>
  <section id="view-memory">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">记忆库</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
      </div>
      <div class="row">
        <div style="flex: 0 0 220px">
          <label>项目</label>
          <select v-model="name" @change="load">
            <option v-for="p in projects" :key="projectName(p)" :value="projectName(p)">{{ projectName(p) }}</option>
          </select>
        </div>
      </div>
      <p class="muted">{{ msg || '角色外貌 / seed / 处境 / 关系决定跨镜一致性；道具和地点用于场景复用。' }}</p>
      <p v-if="data && data.corrupt" class="muted" style="color: #e5484d">记忆文件损坏，已降级为空</p>
    </div>

    <div class="panel">
      <h2>角色（{{ rows(data && data.characters).length }}）</h2>
      <table v-if="rows(data && data.characters).length" class="tbl">
        <thead><tr><th>角色</th><th>英文外貌要点</th><th>seed</th><th>首现镜</th><th>当前处境</th></tr></thead>
        <tbody>
          <tr v-for="c in rows(data && data.characters)" :key="c.key">
            <td>{{ c.key }}</td>
            <td class="muted" style="font-size: 11px">{{ c.appearance_en || c.appearance_prompt || '' }}</td>
            <td>{{ c.seed || '-' }}</td>
            <td>{{ c.first_seen || '-' }}</td>
            <td class="muted">{{ c.state || '' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">还没有角色记忆</p>
    </div>

    <div class="panel">
      <h2>道具（{{ rows(data && data.props).length }}）</h2>
      <table v-if="rows(data && data.props).length" class="tbl">
        <thead><tr><th>道具</th><th>外观要点</th><th>持有者</th></tr></thead>
        <tbody>
          <tr v-for="c in rows(data && data.props)" :key="c.key">
            <td>{{ c.key }}</td>
            <td class="muted">{{ c.appearance_en || c.appearance_prompt || '' }}</td>
            <td>{{ c.holder || '-' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">还没有道具记忆</p>
    </div>

    <div class="panel">
      <h2>世界观 / 剧情摘要</h2>
      <p v-if="data && data.rolling_summary" style="font-size: 13px; line-height: 1.8">{{ data.rolling_summary }}</p>
      <p v-else class="muted">还没有剧情摘要</p>
      <p v-if="data && data.world" class="muted" style="font-size: 12px; margin-top: 8px">
        {{ JSON.stringify(data.world).slice(0, 400) }}
      </p>
    </div>
  </section>
</template>
