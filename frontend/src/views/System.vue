<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../api'

const health = ref(null)
const gpu = ref(null)
const err = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [h, g] = await Promise.all([api.health(), api.gpu()])
    health.value = h
    gpu.value = g
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function providersText(list) {
  return (list || []).join(' / ')
}

onMounted(load)
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">系统状态</h3>
      <div class="toolbar">
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-tag v-if="health" :type="health.ok ? 'success' : 'danger'" size="small">
          {{ health.ok ? '服务正常' : '服务异常' }}
        </el-tag>
      </div>
      <p v-if="health" class="muted">项目目录：{{ health.projects_dir }}</p>
    </div>

    <div class="card">
      <h3 class="section-title">显卡</h3>
      <template v-if="gpu && gpu.available">
        <div v-for="g in gpu.gpus" :key="g.index" class="detail-grid" style="margin-bottom: 14px">
          <div class="detail-item"><span class="muted">型号</span><b>{{ g.name }}</b></div>
          <div class="detail-item"><span class="muted">显存</span><b>{{ g.mem_used_mb }} / {{ g.mem_total_mb }} MB（{{ g.mem_pct }}%）</b></div>
          <div class="detail-item"><span class="muted">利用率</span><b>{{ g.util_pct }}%</b></div>
          <div class="detail-item"><span class="muted">温度</span><b>{{ g.temp_c }} °C</b></div>
          <div class="detail-item"><span class="muted">功耗</span><b>{{ g.power_w }} W</b></div>
        </div>
      </template>
      <el-empty v-else description="没有可用显卡（或未装 nvidia-smi）" :image-size="64" />
    </div>

    <div v-if="health && health.providers" class="card">
      <h3 class="section-title">各环节可用实现</h3>
      <el-descriptions :column="1" border>
        <el-descriptions-item v-for="(list, kind) in health.providers" :key="kind" :label="kind">
          {{ providersText(list) }}
        </el-descriptions-item>
      </el-descriptions>
    </div>
  </div>
</template>
