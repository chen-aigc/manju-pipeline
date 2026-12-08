<script setup>
// 一致性审计页：整集 OK/WARN/FAIL 计数 + 逐镜离群分数。
// 数据来自 /api/audit/{name}/{chapter}，判断逻辑是「批内找异类」而非绝对阈值 ——
// 同一角色同一场景的图应该聚在一起，离群的那几镜多半是换脸或偏色。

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
    data.value = await api.audit(name.value, chapter.value)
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

function levelType(lv) {
  if (lv === 'OK') return 'success'
  if (lv === 'WARN') return 'warning'
  return 'danger'
}

const shots = () => (data.value && data.value.consistency && data.value.consistency.shots) || []
const stats = () => (data.value && data.value.consistency && data.value.consistency.stats) || {}

function mediaUrl(shot) {
  // 一致性报告里给的是磁盘路径，取文件名拼 /media 路由
  const p = String(shot.path || '')
  const file = p.split('\\').pop() || p.split('/').pop()
  if (!file) return ''
  const ch = String(chapter.value).padStart(3, '0')
  return '/media/' + encodeURIComponent(name.value) + '/chapter_' + ch + '/images/' + file
}

onMounted(async () => {
  await loadProjects()
  await load()
})
// 维护要点：
// 1. 一致性分数来自 /api/audit，镜头的 path 是磁盘绝对路径，必须映射成 /media 才能显示；
// 2. 级别是后端大写（OK/WARN/FAIL），新增级别时记得同步 levelType 的映射；
// 3. 这一页刻意不做「按分数排序」以外的事 —— 阈值判断在出图阶段，页面只负责看结果。
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">整集一致性审核（批内找异类）</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-tag v-if="stats().OK !== undefined" type="success" size="small">OK {{ stats().OK }}</el-tag>
        <el-tag v-if="stats().WARN" type="warning" size="small">WARN {{ stats().WARN }}</el-tag>
        <el-tag v-if="stats().FAIL" type="danger" size="small">FAIL {{ stats().FAIL }}</el-tag>
      </div>
      <p class="muted">
        不看绝对阈值，只看「这一集里谁离群」：同一角色的脸/色调应该聚在一起，离群的那几个多半是换脸或偏色。
      </p>
    </div>

    <div class="card">
      <h3 class="section-title">镜头一致性（按离群程度排序）</h3>
      <div v-if="!shots().length" class="muted" style="padding: 12px 0">还没有一致性报告，跑一次审核或出图后再看</div>
      <div v-else class="shot-grid">
        <div v-for="s in shots()" :key="s.shot_id" class="shot-card">
          <el-image v-if="mediaUrl(s)" :src="mediaUrl(s)" :preview-src-list="[mediaUrl(s)]" fit="cover"
                    style="width: 100%; aspect-ratio: 9 / 16" />
          <div class="shot-meta">
            <div><b>{{ s.shot_id }}</b>
              <el-tag :type="levelType(s.level)" size="small" style="margin-left: 6px">{{ s.level }}</el-tag>
            </div>
            <div class="muted">median {{ (s.scores && s.scores.median) || '-' }}</div>
            <div class="muted" style="line-height: 1.4">{{ (s.notes || []).join('；').slice(0, 40) }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
