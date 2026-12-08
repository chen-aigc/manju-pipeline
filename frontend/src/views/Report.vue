<script setup>
// 交付报告页：把素材/审核/成本/成片四份数据合成一张交付检查单。
// 数据来自 /api/assets + /api/audit + /api/projects/{name}/{chapter} + /logs。
// 坑：成本从 logs 的 cost_si 累加（chapterDetail.cost 对老数据是 0）。

import { ref, onMounted, computed } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapter = ref(1)
const assets = ref(null)
const audit = ref(null)
const detail = ref(null)
const logs = ref(null)
const loading = ref(false)
const err = ref('')

async function loadProjects() {
  const p = await api.projects()
  projects.value = Array.isArray(p) ? p : (p.projects || [])
  if (!name.value && projects.value.length) name.value = projectName(projects.value[0])
}

async function load() {
  if (!name.value) return
  loading.value = true
  err.value = ''
  try {
    const [a, au, d, lg] = await Promise.all([
      api.assets(name.value, chapter.value),
      // 审计/章节/日志都可能没跑过（老项目只有素材），
      // 这里用 catch 吞掉是故意的：报告页不该因为缺一份数据整页打不开。
      api.audit(name.value, chapter.value).catch(() => null),
      api.chapterDetail(name.value, chapter.value).catch(() => null),
      api.logs(name.value, chapter.value).catch(() => null),
    ])
    assets.value = a
    audit.value = au
    detail.value = d
    logs.value = lg
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

// summary 由后端算好（total / with_still / with_video / with_audio / complete_pct），
// 前端不再重复统计，避免口径不一致。
const sum = () => (assets.value && assets.value.summary) || {}
const stats = () => (audit.value && audit.value.consistency && audit.value.consistency.stats) || {}
// 成本口径：chapterDetail.cost 是空的（老数据），真实扣费在 logs 每条事件的 cost_si（万分之一元）
const cost = () => {
  const ev = (logs.value && logs.value.events) || []
  const si = ev.reduce((a, e) => a + Number(e.cost_si || 0), 0)
  return (si / 10000).toFixed(2)
}

const checklist = computed(() => [
  { label: '剧本 / 分镜', ok: (sum().total || 0) > 0, detail: `${sum().total || 0} 个镜头` },
  { label: '所有镜有图', ok: (sum().with_still || 0) >= (sum().total || 1), detail: `${sum().with_still || 0}/${sum().total || 0}` },
  { label: '关键镜有视频', ok: (sum().with_video || 0) > 0, detail: `${sum().with_video || 0} 段` },
  { label: '配音齐全', ok: (sum().with_audio || 0) >= (sum().total || 1), detail: `${sum().with_audio || 0}/${sum().total || 0}` },
  { label: '一致性审核无 FAIL', ok: (stats().FAIL || 0) === 0, detail: `OK ${stats().OK || 0} / FAIL ${stats().FAIL || 0}` },
  { label: '成片已生成', ok: !!(detail.value && detail.value.video), detail: detail.value && detail.value.video ? '有' : '无' },
])

function sizeText(n) {
  const v = Number(n || 0)
  if (!v) return '-'
  if (v > 1024 * 1024 * 1024) return (v / 1024 / 1024 / 1024).toFixed(2) + ' GB'
  return Math.round(v / 1024 / 1024) + ' MB'
}

onMounted(async () => {
  await loadProjects()
  await load()
})
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">交付报告（一页看全集）</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-button type="primary" :loading="loading" @click="load">生成报告</el-button>
      </div>
      <p class="muted">把「素材 / 审核 / 成本 / 成片」四份数据合成一张交付清单，对着它判断这一集能不能交。</p>
    </div>

    <div class="card">
      <h3 class="section-title">交付检查单</h3>
      <el-table :data="checklist" size="small">
        <el-table-column prop="label" label="检查项" width="220" />
        <el-table-column label="结果" width="120">
          <template #default="{ row }">
            <el-tag :type="row.ok ? 'success' : 'danger'" size="small">{{ row.ok ? '✅ 通过' : '❌ 未通过' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="detail" label="明细" />
      </el-table>
    </div>

    <div class="card">
      <h3 class="section-title">关键数字</h3>
      <div class="detail-grid">
        <div class="detail-item"><span class="muted">镜头数</span><b>{{ sum().total || 0 }}</b></div>
        <div class="detail-item"><span class="muted">有图</span><b>{{ sum().with_still || 0 }}</b></div>
        <div class="detail-item"><span class="muted">有视频</span><b>{{ sum().with_video || 0 }}</b></div>
        <div class="detail-item"><span class="muted">有配音</span><b>{{ sum().with_audio || 0 }}</b></div>
        <div class="detail-item"><span class="muted">完整度</span><b>{{ sum().complete_pct || 0 }}%</b></div>
        <div class="detail-item"><span class="muted">成片大小</span><b>{{ sizeText(detail && detail.video_size) }}</b></div>
        <div class="detail-item"><span class="muted">成本</span><b>¥{{ cost() }}</b></div>
        <div class="detail-item"><span class="muted">一致性</span><b>OK {{ stats().OK || 0 }} / FAIL {{ stats().FAIL || 0 }}</b></div>
      </div>
    </div>
  </div>
</template>
