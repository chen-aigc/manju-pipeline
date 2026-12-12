<script setup>
// 日志（从 legacy 迁移）：一集的运行事件表 + 自动刷新开关。
// 和「进度页」的实时日志区别：这里可以按项目/集翻历史，不依赖任务是否还在内存里。
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapters = ref([])
const chapter = ref(1)
const events = ref([])
const total = ref(0)
const auto = ref(false)
const msg = ref('')
let timer = null

const STAGE_CN = {
  script: '剧本', image: '出图', video: '视频', audio: '配音',
  bgm: 'BGM', edit: '剪辑', report: '报表', tts: '配音', scene3d: '3D', radio: '电台',
}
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
    const d = await api.logs(name.value, chapter.value)
    events.value = (d && d.events) || []
    total.value = (d && d.total) || events.value.length
  } catch (e) {
    msg.value = '读取失败：' + e.message
    events.value = []
  }
}

function toggleAuto() {
  auto.value = !auto.value
  if (auto.value) timer = setInterval(load, 3000)
  else if (timer) {
    clearInterval(timer)
    timer = null
  }
}

function onProjectChange() {
  syncChapters()
  load()
}

onMounted(async () => {
  await loadProjects()
  await load()
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <section id="view-logs">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">运行日志</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
        <button class="ghost" style="margin-left: 8px" @click="toggleAuto">自动刷新：{{ auto ? '开' : '关' }}</button>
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
        <div style="display: flex; align-items: flex-end">
          <span class="muted">共 {{ total }} 条事件</span>
        </div>
      </div>
      <p class="muted">{{ msg || '事件来自 events.jsonl，每次调用一条（含耗时与单条成本）。' }}</p>
      <div class="scroll-box" style="max-height: 620px; overflow: auto">
        <table class="tbl">
          <thead><tr><th>时间</th><th>阶段</th><th>实现</th><th>镜号</th><th>状态</th><th>耗时</th><th>成本(元)</th><th>详情</th></tr></thead>
          <tbody>
            <tr v-for="(e, i) in events" :key="i">
              <td class="muted">{{ (e.ts || '').replace('T', ' ') }}</td>
              <td>{{ STAGE_CN[e.stage] || e.stage || '-' }}</td>
              <td>{{ e.provider || '-' }}</td>
              <td>{{ e.shot != null ? '#' + e.shot : '-' }}</td>
              <td :style="{ color: e.status === 'failed' ? '#e5484d' : (e.status === 'degraded' ? '#f5a623' : '#2f9e44') }">
                {{ e.status || '' }}
              </td>
              <td class="muted">{{ e.elapsed ? e.elapsed.toFixed(1) + 's' : '-' }}</td>
              <td class="muted">{{ e.cost_si ? (e.cost_si / 10000).toFixed(4) : '0' }}</td>
              <td class="muted" style="font-size: 11px">{{ e.detail || '' }}</td>
            </tr>
            <tr v-if="!events.length"><td colspan="8" class="muted">暂无日志</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
