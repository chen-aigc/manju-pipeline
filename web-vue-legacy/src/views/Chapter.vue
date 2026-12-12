<script setup>
// 成片（从 legacy 迁移）：一集成片信息 + 播放 + 交付物（素材包/报表/日志入口）。
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'

const route = useRoute()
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
    if (route.query.project) name.value = String(route.query.project)
    if (!name.value && projects.value.length) name.value = projectName(projects.value[0])
    syncChapters()
    if (route.query.chapter) chapter.value = Number(route.query.chapter) || 1
  } catch (e) {
    msg.value = '读取项目失败：' + e.message
  }
}

function syncChapters() {
  const p = projects.value.find((x) => projectName(x) === name.value)
  chapters.value = (p && p.chapters) || []
  if (!chapters.value.some((c) => c.chapter === chapter.value)) {
    chapter.value = chapters.value.length ? chapters.value[0].chapter : 1
  }
}

async function load() {
  if (!name.value) return
  msg.value = ''
  try {
    data.value = await api.chapterDetail(name.value, chapter.value)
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
  if (v > 1024 * 1024 * 1024) return (v / 1024 / 1024 / 1024).toFixed(2) + ' GB'
  if (v > 1024 * 1024) return Math.round(v / 1024 / 1024) + ' MB'
  return Math.round(v / 1024) + ' KB'
}

onMounted(async () => {
  await loadProjects()
  await load()
})
</script>

<template>
  <section id="view-chapter">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">成片</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
        <a v-if="data && data.video_url" class="ghost" style="margin-left: 8px" :href="data.video_url" target="_blank">新窗口播放</a>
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
      <p class="muted">{{ msg || '成片信息 + 交付物；导出素材包在「素材」页。' }}</p>
    </div>

    <div class="panel">
      <h2>成片信息</h2>
      <div v-if="data" class="stat-row" style="margin-bottom: 12px">
        <div class="stat"><span class="muted">状态</span><b>{{ data.video ? '已生成' : '未生成' }}</b></div>
        <div class="stat"><span class="muted">大小</span><b>{{ sizeText(data.video_size) }}</b></div>
        <div class="stat"><span class="muted">分辨率</span><b>{{ data.video_w || '-' }} × {{ data.video_h || '-' }}</b></div>
        <div class="stat"><span class="muted">时长</span><b>{{ data.video_duration || '-' }}</b></div>
        <div class="stat"><span class="muted">4K</span><b>{{ data.is_4k ? '是' : '否' }}</b></div>
      </div>
      <video v-if="data && data.video_url" :src="data.video_url" controls
             style="width: 100%; max-width: 640px; border-radius: 10px; background: #000"></video>
      <p v-else class="muted">这一集还没有成片</p>
    </div>

    <div v-if="data && data.records && data.records.length" class="panel">
      <h2>阶段记录</h2>
      <table class="tbl">
        <thead><tr><th>阶段</th><th>实现</th><th>状态</th><th>成本(元)</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in data.records" :key="i">
            <td>{{ r.stage }}</td>
            <td>{{ r.provider || '-' }}</td>
            <td>{{ r.status || '-' }}</td>
            <td class="muted">{{ r.cost_yuan || '-' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
