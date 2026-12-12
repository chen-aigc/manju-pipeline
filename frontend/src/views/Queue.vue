<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../api'

const q = ref(null)
const loading = ref(false)
const err = ref('')
const maxConcurrent = ref(1)

async function load() {
  loading.value = true
  err.value = ''
  try {
    q.value = await api.queue()
    if (q.value && q.value.max_concurrent) maxConcurrent.value = q.value.max_concurrent
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

async function saveConcurrency() {
  try {
    await api.setConcurrency(Number(maxConcurrent.value))
    await load()
  } catch (e) {
    err.value = e.message
  }
}

async function cancelJob(id) {
  try {
    await api.cancelJob(id)
    await load()
  } catch (e) {
    err.value = e.message
  }
}

function pct(row) {
  const pr = row && row.progress
  if (!pr || !pr.total) return 0
  return Math.min(100, Math.round((Number(pr.done || 0) / Number(pr.total)) * 100))
}

onMounted(load)
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">任务队列</h3>
      <div class="toolbar">
        <span class="muted">最大并发</span>
        <el-input-number v-model="maxConcurrent" :min="1" :max="16" />
        <el-button type="primary" :loading="loading" @click="saveConcurrency">保存并发</el-button>
        <el-button @click="load">刷新</el-button>
        <el-tag v-if="q" size="small">运行 {{ q.running_count || 0 }} / 排队 {{ q.queued_count || 0 }}</el-tag>
      </div>
      <p class="muted">
        并发上限按机器能力设：一台机器同时跑多集会抢显存/CPU，反而拖慢；单机自用一般 1~2 就够。
      </p>
    </div>

    <div class="card">
      <h3 class="section-title">正在运行</h3>
      <el-table v-if="q && q.running && q.running.length" :data="q.running" size="small">
        <el-table-column prop="id" label="任务" width="120" />
        <el-table-column prop="project" label="项目" width="150" />
        <el-table-column prop="stage" label="阶段" width="100" />
        <el-table-column prop="priority" label="优先级" width="100" />
        <el-table-column label="进度">
          <template #default="{ row }"><el-progress :percentage="pct(row)" :stroke-width="8" /></template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button size="small" type="danger" @click="cancelJob(row.id)">取消</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="没有正在跑的任务" :image-size="64" />
    </div>

    <div class="card">
      <h3 class="section-title">排队中</h3>
      <el-table v-if="q && q.queued && q.queued.length" :data="q.queued" size="small">
        <el-table-column prop="id" label="任务" width="120" />
        <el-table-column prop="project" label="项目" width="150" />
        <el-table-column prop="stage" label="阶段" width="100" />
        <el-table-column prop="priority" label="优先级" width="100" />
        <el-table-column prop="priority_score" label="分值" width="90" />
      </el-table>
      <el-empty v-else description="队列为空" :image-size="64" />
    </div>
  </div>
</template>
