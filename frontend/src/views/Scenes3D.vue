<script setup>
// 3D 场景页：场景列表 + 可用状态。
// 数据来自 /api/3d/scenes；默认关闭（要 Blender 可执行文件）。
// 为什么留着：2D 水墨风不需要 3D，但真要做 3D 剧目时接口和场景文件都在。

import { ref, onMounted } from 'vue'
import { api } from '../api'

const data = ref(null)
const loading = ref(false)
const err = ref('')

async function load() {
  loading.value = true
  err.value = ''
  try {
    data.value = await api.scenes3d()
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">3D 场景渲染</h3>
      <div class="toolbar">
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-tag v-if="data" :type="data.available ? 'success' : 'info'" size="small">
          {{ data.available ? '可用' : '未启用' }}
        </el-tag>
      </div>
      <p v-if="data && data.note" class="muted">{{ data.note }}</p>
      <p class="muted">
        为什么默认关：漫剧是 2D 水墨风，3D 要建模 + 打光，性价比远低于 AI 直接出图。
        这一页留着是因为接口和场景文件都在，真要做 3D 剧目时能直接接上。
      </p>
    </div>

    <div class="card">
      <h3 class="section-title">场景（{{ (data && data.scenes && data.scenes.length) || 0 }}）</h3>
      <el-table v-if="data && data.scenes && data.scenes.length" :data="data.scenes" size="small">
        <el-table-column prop="name" label="场景" width="160" />
        <el-table-column prop="path" label="文件" show-overflow-tooltip />
      </el-table>
      <el-empty v-else description="没有场景文件" :image-size="64" />
    </div>
  </div>
</template>
