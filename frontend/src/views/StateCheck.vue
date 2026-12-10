<script setup>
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
    data.value = await api.statecheck(name.value, chapter.value)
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

const summary = () => (data.value && data.value.summary) || {}
const issues = () => (data.value && data.value.issues) || []

function issueType(lv) {
  if (lv === 'error') return 'danger'
  if (lv === 'warn') return 'warning'
  return 'info'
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
      <h3 class="section-title">状态巡检</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-button type="primary" :loading="loading" @click="load">开始体检</el-button>
        <el-tag v-if="data" :type="data.ok ? 'success' : 'warning'" size="small">
          {{ data.ok ? '一致' : '有偏差' }}
        </el-tag>
      </div>
      <p class="muted">
        核对两件事：state.json 记的「做过的活」和磁盘上真实文件是否一致。
        不一致会导致下次重跑以为没做过而重复生成（图 ¥0.2/张、视频 ¥4/段，整集重跑几十块）。
      </p>
    </div>

    <div class="card">
      <h3 class="section-title">汇总</h3>
      <div class="detail-grid">
        <div class="detail-item"><span class="muted">条目</span><b>{{ summary().items || 0 }}</b></div>
        <div class="detail-item"><span class="muted">状态</span><b>{{ JSON.stringify(summary().by_status || {}) }}</b></div>
        <div class="detail-item"><span class="muted">磁盘最新</span><b>{{ summary().disk_newest || '-' }}</b></div>
        <div class="detail-item"><span class="muted">状态更新时间</span><b>{{ summary().state_updated_at || '-' }}</b></div>
        <div class="detail-item"><span class="muted">错/警/讯</span><b>{{ summary().errors || 0 }} / {{ summary().warns || 0 }} / {{ summary().infos || 0 }}</b></div>
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">问题清单（{{ issues().length }}）</h3>
      <el-table v-if="issues().length" :data="issues()" size="small">
        <el-table-column label="级别" width="100">
          <template #default="{ row }">
            <el-tag :type="issueType(row.level)" size="small">{{ row.level }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="kind" label="类型" width="140" />
        <el-table-column prop="item" label="条目" width="160" />
        <el-table-column prop="detail" label="说明" show-overflow-tooltip />
      </el-table>
      <el-empty v-else description="没有发现问题" :image-size="64" />
    </div>
  </div>
</template>
