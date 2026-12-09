<script setup>
// 章节页：成片信息（大小/分辨率/成本）+ 播放器 + 阶段记录 + 一键重跑。
// 数据来自 /api/projects/{name}/{chapter}。
// 注意：cost.known_yuan 对老数据可能是 0，真实扣费要看 logs 的 cost_si。

import { ref, onMounted } from 'vue'
import { api } from '../api'
import { stageLabel } from '../labels'

const projects = ref([])
const name = ref('')
const chapter = ref(1)
const detail = ref(null)
const loading = ref(false)
const err = ref('')

async function loadProjects() {
  try {
    const p = await api.projects()
    projects.value = Array.isArray(p) ? p : (p.projects || [])
    if (!name.value && projects.value.length) name.value = projectName(projects.value[0])
  } catch (e) {
    err.value = e.message
  }
}

async function load() {
  if (!name.value) return
  loading.value = true
  err.value = ''
  try {
    detail.value = await api.chapterDetail(name.value, chapter.value)
  } catch (e) {
    err.value = e.message
    detail.value = null
  } finally {
    loading.value = false
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

function sizeText(bytes) {
  const n = Number(bytes || 0)
  if (!n) return '-'
  if (n > 1024 * 1024 * 1024) return (n / 1024 / 1024 / 1024).toFixed(2) + ' GB'
  return Math.round(n / 1024 / 1024) + ' MB'
}

async function retry() {
  try {
    await api.retryChapter(name.value, chapter.value)
    err.value = ''
  } catch (e) {
    err.value = e.message
  }
}

onMounted(async () => {
  await loadProjects()
  await load()
})
// 维护要点：
// 1. 「重跑这一集」是昂贵操作（可能几十块），按钮故意没有二次确认以外的保护，别写自动触发；
// 2. cost.known_yuan 对 2026-11 之前的老数据是 0，看真实花费要配合日志页/账单页；
// 3. video_url 是后端拼好的 /media 地址，前端不要再拼一遍（拼错就是 404）。
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">章节详情</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-button @click="retry">重跑这一集</el-button>
      </div>

      <el-empty v-if="!detail && !loading" description="没有这一集的数据" :image-size="72" />
      <template v-else-if="detail">
        <div class="detail-grid">
          <div class="detail-item"><span class="muted">成片</span><b>{{ detail.video ? '已生成' : '未生成' }}</b></div>
          <div class="detail-item"><span class="muted">大小</span><b>{{ sizeText(detail.video_size) }}</b></div>
          <div class="detail-item"><span class="muted">时长</span><b>{{ detail.video_duration || '-' }}</b></div>
          <div class="detail-item"><span class="muted">分辨率</span><b>{{ detail.video_w || '-' }} × {{ detail.video_h || '-' }}</b></div>
          <div class="detail-item"><span class="muted">4K</span><b>{{ detail.is_4k ? '是' : '否' }}</b></div>
          <div class="detail-item"><span class="muted">成本</span><b>¥{{ (detail.cost && detail.cost.known_yuan) || '0.00' }}</b></div>
        </div>

        <div v-if="detail.video_url" style="margin-top: 16px">
          <video :src="detail.video_url" controls style="width: 100%; max-width: 560px; border-radius: 12px; background: #000" />
        </div>
      </template>
    </div>

    <div class="card">
      <h3 class="section-title">阶段记录</h3>
      <el-table v-if="detail && detail.records && detail.records.length" :data="detail.records" size="small">
        <el-table-column label="阶段" width="110">
          <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
        </el-table-column>
        <el-table-column prop="provider" label="实现" width="140" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="shots" label="镜头" width="90" />
        <el-table-column prop="cost_yuan" label="成本(¥)" width="110" />
      </el-table>
      <el-empty v-else description="暂无阶段记录" :image-size="64" />
    </div>
  </div>
</template>
