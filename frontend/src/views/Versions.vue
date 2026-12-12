<script setup>
// 版本页：剧本版本数 + 最新版本信息 + 项目快照列表。
// 数据来自 /api/versions/{name}/{chapter}。
// 存在的意义：改剧本前先存快照，改坏了能回滚（回滚 0 元，重跑一集几十块）。

import { ref, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapter = ref(1)
const data = ref(null)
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
    data.value = await api.versions(name.value, chapter.value)
  } catch (e) {
    err.value = e.message
    data.value = null
  } finally {
    loading.value = false
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

// 剧本 JSON 通常几十 KB，用 B/KB 两档就够，不必上 MB 档位。
function sizeText(n) {
  const v = Number(n || 0)
  if (!v) return '-'
  return v > 1024 ? (v / 1024).toFixed(1) + ' KB' : v + ' B'
}

onMounted(async () => {
  await loadProjects()
  await load()
})
// 维护要点：
// 1. script_versions 是「剧本 JSON 的版本数」，snapshot_list 是「整个项目目录的快照」，
//    两者不是一回事：前者回滚剧本，后者回滚全部产物；
// 2. 快照体积可能很大，列表只显示元信息，不要在这里做预览；
// 3. 回滚前先看 sha1，确认是想要的那一版。
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">版本与快照</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-tag v-if="data" size="small">剧本版本 {{ data.script_versions }} / 快照 {{ data.snapshots }}</el-tag>
      </div>
      <p class="muted">
        改剧本前先存快照：改坏了能回滚，不用重跑整集（重跑一集几十块，回滚是 0 元）。
      </p>
    </div>

    <div class="card">
      <h3 class="section-title">最新剧本版本</h3>
      <div v-if="data && data.script_latest" class="detail-grid">
        <div class="detail-item"><span class="muted">版本 ID</span><b>{{ data.script_latest.id }}</b></div>
        <div class="detail-item"><span class="muted">原因</span><b>{{ data.script_latest.reason || '-' }}</b></div>
        <div class="detail-item"><span class="muted">时间</span><b>{{ data.script_latest.ts || '-' }}</b></div>
        <div class="detail-item"><span class="muted">大小</span><b>{{ sizeText(data.script_latest.size) }}</b></div>
        <div class="detail-item"><span class="muted">sha1</span><b>{{ data.script_latest.sha1 || '-' }}</b></div>
      </div>
      <el-empty v-else description="还没有剧本版本" :image-size="64" />
    </div>

    <div class="card">
      <h3 class="section-title">项目快照</h3>
      <el-table v-if="data && data.snapshot_list && data.snapshot_list.length" :data="data.snapshot_list" size="small">
        <el-table-column prop="name" label="名称" width="140" />
        <el-table-column prop="chapter" label="集" width="70" />
        <el-table-column prop="ts" label="时间" width="180" />
        <el-table-column prop="image_count" label="图片数" width="90" />
        <el-table-column label="包含文件" show-overflow-tooltip>
          <template #default="{ row }">{{ (row.files || []).join(', ') }}</template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="还没有快照" :image-size="64" />
    </div>
  </div>
</template>
