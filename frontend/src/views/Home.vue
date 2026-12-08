<script setup>
// 总览页：新建剧集 + 项目卡片 + 最近任务。
// 数据来自 /api/projects（带封面缩略图）和 /api/jobs?limit=10。
// 坑：job.progress 是 {done, total} 对象，不是百分比，得前端自己算。

import { ref, onMounted } from 'vue'
import { api } from '../api'
import { stageLabel } from '../labels'

const projects = ref([])
const jobs = ref([])
const loading = ref(false)
const err = ref('')

const form = ref({
  project: '',
  chapter: 1,
  topic: '',
  target_shots: 8,
  stages: ['script', 'image', 'audio', 'edit'],
})

const STAGES = [
  { key: 'script', label: '剧本' },
  { key: 'image', label: '出图' },
  { key: 'video', label: '出视频' },
  { key: 'audio', label: '配音' },
  { key: 'bgm', label: '配乐' },
  { key: 'edit', label: '剪辑' },
  { key: 'report', label: '报告' },
]

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [p, j] = await Promise.all([api.projects(), api.jobs(10)])
    // 后端返回可能是数组或 {projects: []}，这里两种都兜住
    projects.value = Array.isArray(p) ? p : (p.projects || [])
    jobs.value = Array.isArray(j) ? j : (j.jobs || [])
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

async function createJob() {
  if (!form.value.project) {
    err.value = '先选一个项目'
    return
  }
  try {
    await api.createJob({
      project: form.value.project,
      chapter: form.value.chapter,
      topic: form.value.topic,
      target_shots: form.value.target_shots,
      stages: form.value.stages,
      priority: 'normal',
    })
    await load()
  } catch (e) {
    err.value = e.message
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

// 后端 job.progress 是 {done, total}，不是百分比
function pct(row) {
  const pr = row && row.progress
  if (!pr || !pr.total) return 0
  return Math.min(100, Math.round((Number(pr.done || 0) / Number(pr.total)) * 100))
}

onMounted(load)
// 维护要点：
// 1. createJob 的 stages 是「这次要跑到哪一步」，不是「跳过哪一步」—— 语义别反；
// 2. 项目接口返回带封面缩略图（cover_thumb），用它做卡片，别用 cover 原图（原图几 MB）；
// 3. /api/jobs 返回的 progress 是 {done,total}，百分比要前端算（pct 函数）。
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">新建剧集</h3>
      <el-form :inline="true" label-width="80px">
        <el-form-item label="项目">
          <el-select v-model="form.project" placeholder="选项目" filterable style="width: 180px">
            <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
          </el-select>
        </el-form-item>
        <el-form-item label="集数">
          <el-input-number v-model="form.chapter" :min="1" :max="99" />
        </el-form-item>
        <el-form-item label="镜头数">
          <el-input-number v-model="form.target_shots" :min="1" :max="60" />
        </el-form-item>
        <el-form-item label="阶段">
          <el-checkbox-group v-model="form.stages">
            <el-checkbox v-for="s in STAGES" :key="s.key" :label="s.key">{{ s.label }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="选题">
          <el-input v-model="form.topic" placeholder="一句话选题（可留空）" style="width: 280px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="loading" @click="createJob">开始生成</el-button>
          <el-button @click="load">刷新</el-button>
        </el-form-item>
      </el-form>
    </div>

    <div class="card">
      <h3 class="section-title">我的项目</h3>
      <el-empty v-if="!projects.length" description="还没有项目" :image-size="72" />
      <div class="proj-row">
        <div v-for="p in projects" :key="projectName(p)" class="proj-item">
          <el-image v-if="p.cover_thumb" :src="p.cover_thumb" fit="cover" class="proj-cover" />
          <div class="proj-meta">
            <b>{{ projectName(p) }}</b>
            <div class="muted">{{ (p.chapters || []).length }} 集 ｜ {{ p.updated_at || '' }}</div>
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">最近任务</h3>
      <el-table v-if="jobs.length" :data="jobs" size="small" style="width: 100%">
        <el-table-column prop="id" label="任务" width="120" />
        <el-table-column prop="project" label="项目" width="160" />
        <el-table-column prop="status" label="状态" width="110" />
        <el-table-column label="阶段" width="110">
          <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
        </el-table-column>
        <el-table-column label="进度" width="180">
          <template #default="{ row }">
            <el-progress :percentage="pct(row)" :stroke-width="8" />
          </template>
        </el-table-column>
        <el-table-column prop="title" label="标题" show-overflow-tooltip />
      </el-table>
      <el-empty v-else description="暂无任务" :image-size="72" />
    </div>
  </div>
</template>
