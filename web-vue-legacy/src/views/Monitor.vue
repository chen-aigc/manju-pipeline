<script setup>
// 实时监控（从 legacy 迁移）：所有在跑的进度快照（/api/progress/all）。
// 与「进度页」区别：这里一次看全部任务，不选单个。
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'

const jobs = ref([])
const msg = ref('')
const auto = ref(false)
let timer = null

const STAGE_CN = {
  script: '剧本', image: '出图', video: '视频', audio: '配音',
  bgm: 'BGM', edit: '剪辑', report: '报表',
}

async function load() {
  msg.value = ''
  try {
    const d = await api.progressAll()
    jobs.value = d.jobs || []
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

function toggleAuto() {
  auto.value = !auto.value
  if (auto.value) timer = setInterval(load, 2000)
  else if (timer) {
    clearInterval(timer)
    timer = null
  }
}

function pct(j) {
  const p = j.progress || { done: 0, total: 1 }
  return p.total ? Math.round((p.done / p.total) * 100) : 0
}

onMounted(load)
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <section id="view-monitor">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">实时监控</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
        <button class="ghost" style="margin-left: 8px" @click="toggleAuto">自动刷新：{{ auto ? '开' : '关' }}</button>
      </div>
      <p class="muted">{{ msg || '所有在跑任务的进度快照（来自内存 tracker，服务重启后清空）。' }}</p>
      <table v-if="jobs.length" class="tbl">
        <thead><tr><th>任务</th><th>项目</th><th>集</th><th>阶段</th><th>进度</th><th>状态</th></tr></thead>
        <tbody>
          <tr v-for="j in jobs" :key="j.id || j.job_id">
            <td class="muted">{{ (j.id || j.job_id || '').slice(0, 10) }}</td>
            <td>{{ j.project }}</td>
            <td>{{ j.chapter }}</td>
            <td>{{ STAGE_CN[j.stage] || j.stage || '-' }}</td>
            <td>
              <div class="bar" style="height: 8px"><i :style="{ width: pct(j) + '%' }"></i></div>
              <span class="muted" style="font-size: 11px">{{ pct(j) }}%</span>
            </td>
            <td>{{ j.status }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">当前没有在跑的任务</p>
    </div>
  </section>
</template>
