<script setup>
// 队列页：运行中/排队中任务、最大并发、单任务取消。
// 数据来自 /api/jobs/queue；改并发走 POST /api/jobs/concurrency。
// 单机自用并发给 1~2 就够，多了只会抢显存/CPU。

import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'
import { stageLabel } from '../labels'
import { usePolling } from '../resilience'

const q = ref(null)
const loading = ref(false)
const err = ref('')
const maxConcurrent = ref(1)

async function load(opts = {}) {
  // 轮询时静默刷新：不闪 loading、失败不清空已有数据（避免页面「跳一下」）
  const silent = opts && opts.silent
  if (!silent) loading.value = true
  if (!silent) err.value = ''
  try {
    q.value = await api.queue()
    if (q.value && q.value.max_concurrent) maxConcurrent.value = q.value.max_concurrent
  } catch (e) {
    if (!silent) err.value = e.message
  } finally {
    if (!silent) loading.value = false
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
    await ElMessageBox.confirm(
      '取消后这一集当前进度会保留（已完成的镜不会重跑），确定取消吗？',
      '取消任务',
      { type: 'warning', confirmButtonText: '取消任务', cancelButtonText: '再等等' },
    )
  } catch (e) {
    return // 用户点了「再等等」
  }
  try {
    await api.cancelJob(id)
    ElMessage.success('已请求取消')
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

// 队列页必须自动刷新：长任务跑完时用户不该靠手点「刷新」才知道
usePolling(() => load({ silent: true }), 3000)
// 维护要点：
// 1. 改并发的 POST 是「全局设置」不是「本页筛选」，保存后会影响所有任务调度；
// 2. running 和 queued 分开两张表：混在一起看不出「卡住」还是「没轮到」；
// 3. 取消按钮只对 running 有意义，queued 直接撤回即可（后端会处理）。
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
        <el-table-column label="发起人" width="110">
          <template #default="{ row }">{{ row.owner || '—' }}</template>
        </el-table-column>
        <el-table-column label="阶段" width="100">
          <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
        </el-table-column>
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
        <el-table-column label="发起人" width="110">
          <template #default="{ row }">{{ row.owner || '—' }}</template>
        </el-table-column>
        <el-table-column prop="stage" label="阶段" width="100" />
        <el-table-column prop="priority" label="优先级" width="100" />
        <el-table-column prop="priority_score" label="分值" width="90" />
      </el-table>
      <el-empty v-else description="队列为空" :image-size="64" />
    </div>
  </div>
</template>
