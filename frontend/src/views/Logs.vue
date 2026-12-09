<script setup>
// 日志页：一集的运行事件流（阶段/实现/镜号/状态/耗时/成本），可按阶段筛。
// 数据来自 /api/projects/{name}/{chapter}/logs。
// 坑：events[].cost_si 单位是「万分之一元」，展示要除以 10000。

import { ref, onMounted, computed } from 'vue'
import { api } from '../api'
import { stageLabel, providerLabel, statusLabel } from '../labels'

const projects = ref([])
const name = ref('')
const chapter = ref(1)
const events = ref([])
const total = ref(0)
const loading = ref(false)
const err = ref('')
const stageFilter = ref('')

// 阶段筛选项从事件里现算，不写死 STAGES —— 历史事件里可能有已下线的阶段名，
// 写死会让那些事件筛不出来。
const stages = computed(() => [...new Set(events.value.map((e) => e.stage).filter(Boolean))])
const filtered = computed(() =>
  stageFilter.value ? events.value.filter((e) => e.stage === stageFilter.value) : events.value,
)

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
    const d = await api.logs(name.value, chapter.value)
    events.value = (d && d.events) || []
    total.value = (d && d.total) || events.value.length
  } catch (e) {
    err.value = e.message
    events.value = []
  } finally {
    loading.value = false
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

function costYuan(si) {
  return si ? (Number(si) / 10000).toFixed(4) : '0'
}

function statusType(s) {
  if (s === 'ok') return 'success'
  if (s === 'degraded') return 'warning'
  return 'danger'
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
      <h3 class="section-title">运行日志</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-select v-model="stageFilter" placeholder="全部阶段" clearable style="width: 160px">
          <el-option v-for="s in stages" :key="s" :label="stageLabel(s)" :value="s" />
        </el-select>
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <span class="muted">共 {{ total }} 条事件</span>
      </div>

      <el-table v-if="filtered.length" :data="filtered" size="small" max-height="620">
        <el-table-column prop="ts" label="时间" width="170" />
        <el-table-column label="阶段" width="100">
          <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
        </el-table-column>
        <el-table-column label="实现" width="180">
          <template #default="{ row }">
            <span :title="row.provider">{{ providerLabel(row.provider) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="shot" label="镜号" width="80" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="90">
          <template #default="{ row }">{{ row.elapsed ? row.elapsed.toFixed(1) + 's' : '-' }}</template>
        </el-table-column>
        <el-table-column label="成本(¥)" width="100">
          <template #default="{ row }">{{ costYuan(row.cost_si) }}</template>
        </el-table-column>
        <el-table-column prop="detail" label="详情" show-overflow-tooltip />
      </el-table>
      <el-empty v-else description="暂无日志" :image-size="72" />
    </div>
  </div>
</template>
