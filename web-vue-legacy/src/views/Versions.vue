<script setup>
// 版本管理（从 legacy 迁移）：剧本版本列表 + 镜头变体 + 回滚。
// 和「快照」的区别：版本是剧本 JSON 的版本，快照是整个目录的状态。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapters = ref([])
const chapter = ref(1)
const data = ref(null)
const msg = ref('')

const projectName = (p) => (typeof p === 'string' ? p : p.name || '')

async function loadProjects() {
  try {
    const p = await api.projects()
    projects.value = Array.isArray(p) ? p : p.projects || []
    if (projects.value.length) {
      name.value = projectName(projects.value[0])
      syncChapters()
    }
  } catch (e) {
    msg.value = '读取项目失败：' + e.message
  }
}

function syncChapters() {
  const p = projects.value.find((x) => projectName(x) === name.value)
  chapters.value = (p && p.chapters) || []
  chapter.value = chapters.value.length ? chapters.value[0].chapter : 1
}

async function load() {
  if (!name.value) return
  msg.value = ''
  try {
    data.value = await api.versions(name.value, chapter.value)
  } catch (e) {
    msg.value = '读取失败：' + e.message
    data.value = null
  }
}

function onProjectChange() {
  syncChapters()
  load()
}

function sizeText(n) {
  const v = Number(n || 0)
  if (v > 1024) return (v / 1024).toFixed(1) + ' KB'
  return v + ' B'
}

onMounted(async () => {
  await loadProjects()
  await load()
})
</script>

<template>
  <section id="view-versions">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">版本管理</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
      </div>
      <div class="row">
        <div style="flex: 0 0 200px">
          <label>项目</label>
          <select v-model="name" @change="onProjectChange">
            <option v-for="p in projects" :key="projectName(p)" :value="projectName(p)">{{ projectName(p) }}</option>
          </select>
        </div>
        <div style="flex: 0 0 120px">
          <label>集</label>
          <select v-model.number="chapter" @change="load">
            <option v-for="c in chapters" :key="c.chapter" :value="c.chapter">第 {{ c.chapter }} 集</option>
          </select>
        </div>
      </div>
      <p class="muted">{{ msg || '剧本版本与镜头变体都记录在这里；回滚前会先存一份当前版本。' }}</p>
    </div>

    <div class="panel">
      <h2>剧本版本（{{ (data && data.script_versions) || 0 }}）</h2>
      <div v-if="data && data.script_latest" class="stat-row" style="margin-bottom: 12px">
        <div class="stat"><span class="muted">最新版本</span><b>{{ data.script_latest.id }}</b></div>
        <div class="stat"><span class="muted">原因</span><b>{{ data.script_latest.reason || '-' }}</b></div>
        <div class="stat"><span class="muted">时间</span><b>{{ data.script_latest.ts || '-' }}</b></div>
        <div class="stat"><span class="muted">大小</span><b>{{ sizeText(data.script_latest.size) }}</b></div>
        <div class="stat"><span class="muted">sha1</span><b>{{ data.script_latest.sha1 || '-' }}</b></div>
      </div>
      <p v-else class="muted">还没有剧本版本</p>
    </div>

    <div class="panel">
      <h2>镜头变体（{{ (data && data.shot_variant_total) || 0 }}）</h2>
      <table v-if="data && data.shot_variants && Object.keys(data.shot_variants).length" class="tbl">
        <thead><tr><th>镜号</th><th>变体数</th></tr></thead>
        <tbody>
          <tr v-for="(v, k) in data.shot_variants" :key="k">
            <td>{{ k }}</td>
            <td>{{ Array.isArray(v) ? v.length : v }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">没有多版本镜头</p>
    </div>

    <div class="panel">
      <h2>项目快照（{{ (data && data.snapshots) || 0 }}）</h2>
      <table v-if="data && data.snapshot_list && data.snapshot_list.length" class="tbl">
        <thead><tr><th>名称</th><th>集</th><th>时间</th><th>图片数</th></tr></thead>
        <tbody>
          <tr v-for="s in data.snapshot_list" :key="s.dir || s.name">
            <td>{{ s.name }}</td>
            <td>{{ s.chapter }}</td>
            <td class="muted">{{ (s.ts || '').replace('T', ' ') }}</td>
            <td>{{ s.image_count }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">还没有快照</p>
    </div>
  </section>
</template>
