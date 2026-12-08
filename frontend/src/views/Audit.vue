<script setup>
// 人工审核页：逐镜标废/取消，标废后重跑只跑这些镜。
// 数据来自 /api/assets（出图）+ /api/review（已标废列表），两个接口并行取。
// 为什么分开：标记是独立小文件，不该和素材清单耦合。

import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapter = ref(1)
const shots = ref([])
const badSet = ref(new Set())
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
    // 素材 + 已标废列表并行（和原生版一样：两个接口都要）
    // 素材清单和废图标记是两个独立接口，并行拉；
    // 串行会在网络慢时让人以为页面卡住，而这两个请求之间没有依赖关系。
    const [assets, review] = await Promise.all([
      api.assets(name.value, chapter.value),
      api.reviewList(name.value, chapter.value),
    ])
    shots.value = (assets && assets.shots) || []
    const items = (review && (review.items || [])) || []
    badSet.value = new Set(items.map((x) => Number(x.shot)))
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

function stillUrl(s) {
  // 同 Assets：磁盘路径要换成 /media 静态路由（字符串拼接，避开模板字符串转义）
  const f = s && s.files && s.files.still
  if (!f || !f.name) return ''
  const ch = String(chapter.value).padStart(3, '0')
  return '/media/' + encodeURIComponent(name.value) + '/chapter_' + ch + '/images/' + f.name
}

async function toggle(s) {
  const shot = Number(s.index)
  const isBad = badSet.value.has(shot)
  try {
    await api.reviewToggle(name.value, chapter.value, shot, { bad: !isBad })
    const next = new Set(badSet.value)
    if (isBad) next.delete(shot)
    else next.add(shot)
    badSet.value = next
    ElMessage.success(isBad ? `已取消 #${shot}` : `已标废 #${shot}`)
  } catch (e) {
    ElMessage.error(e.message)
  }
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
      <h3 class="section-title">人工审核（标废后只重跑这些镜）</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <span class="muted">已标废 {{ badSet.size }} 镜 / 共 {{ shots.length }} 镜</span>
      </div>

      <el-empty v-if="!shots.length && !loading" description="这一集还没有素材" :image-size="80" />
      <div v-else class="shot-grid">
        <div v-for="s in shots" :key="s.index" class="shot-card" :class="{ 'shot-bad': badSet.has(Number(s.index)) }">
          <el-image
            v-if="stillUrl(s)"
            :src="stillUrl(s)"
            :preview-src-list="[stillUrl(s)]"
            fit="cover"
            style="width: 100%; aspect-ratio: 9 / 16"
          />
          <div
            v-else
            style="aspect-ratio: 9 / 16; display: flex; align-items: center; justify-content: center; background: #f5f7fa; color: #909399; font-size: 12px"
          >
            暂无图
          </div>
          <div class="shot-meta">
            <div><b>#{{ s.index }}</b> {{ s.shot_type || '' }}</div>
            <el-button
              size="small"
              :type="badSet.has(Number(s.index)) ? 'danger' : 'default'"
              style="margin-top: 6px; width: 100%"
              @click="toggle(s)"
            >
              {{ badSet.has(Number(s.index)) ? '取消标废' : '标为废图' }}
            </el-button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
