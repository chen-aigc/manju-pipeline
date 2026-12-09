<script setup>
// 素材页：一集 40 镜的静帧网格 + 有图/有视频汇总。
// 数据来自 /api/assets/{name}/{chapter}（shot 的 files.still 是磁盘绝对路径）。
// 坑：绝对路径浏览器打不开，必须映射成 /media/<项目>/chapter_00X/images/<文件名>。

import { ref, onMounted, computed } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapter = ref(1)
const shots = ref([])
const summary = ref(null)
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

async function loadAssets() {
  if (!name.value) return
  loading.value = true
  err.value = ''
  try {
    const d = await api.assets(name.value, chapter.value)
    shots.value = (d && d.shots) || []
    summary.value = (d && d.summary) || null
  } catch (e) {
    err.value = e.message
    shots.value = []
  } finally {
    loading.value = false
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

function stillUrl(s) {
  // 后端返回的是磁盘绝对路径（D:\...），浏览器打不开；
  // 要换成 /media/<项目>/chapter_00X/images/<文件名> 这个静态路由。
  // 用字符串拼接而不是模板字符串：这文件被脚本批量改过两次，模板字符串容易被转义吃掉。
  const f = s && s.files && s.files.still
  if (!f || !f.name) return ''
  const ch = String(chapter.value).padStart(3, '0')
  return '/media/' + encodeURIComponent(name.value) + '/chapter_' + ch + '/images/' + f.name
}

// 只统计「真的能显示出图」的镜数：接口里 with_still 是后端数的，
// 这里按前端实际能拼出 URL 的再数一遍，两边不一致时以页面为准。
const withImage = computed(() => shots.value.filter((s) => stillUrl(s)).length)

onMounted(async () => {
  await loadProjects()
  await loadAssets()
})
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">素材管理</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="loadAssets">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="loadAssets" />
        <el-button type="primary" :loading="loading" @click="loadAssets">刷新</el-button>
        <span class="muted">
          共 {{ shots.length }} 镜，已出图 {{ withImage }} 镜
          <template v-if="summary">
            ｜ 有图 {{ summary.with_still }}/{{ summary.total }}，有视频 {{ summary.with_video }}
          </template>
        </span>
      </div>

      <el-empty v-if="!shots.length && !loading" description="这一集还没有素材" :image-size="80" />
      <div v-else class="shot-grid">
        <div v-for="s in shots" :key="s.index" class="shot-card">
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
            <div class="muted">{{ (s.scene || '').slice(0, 24) }}</div>
            <div class="muted">变体 {{ (s.files && s.files.still && s.files.still.variants) || 0 }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
