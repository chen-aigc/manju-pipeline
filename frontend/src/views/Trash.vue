<script setup>
// 回收站页：删除批次列表 + 恢复/彻底删除。
// 数据来自 /api/trash；恢复走 /api/trash/{id}/restore。
// 为什么要有：误删是真实事故，回收站比「确认弹窗」可靠得多。

import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'

const items = ref([])
const loading = ref(false)
const err = ref('')

async function load() {
  loading.value = true
  err.value = ''
  try {
    const d = await api.trash()
    items.value = (d && d.items) || []
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

function sizeText(n) {
  const v = Number(n || 0)
  if (!v) return '-'
  if (v > 1024 * 1024) return (v / 1024 / 1024).toFixed(1) + ' MB'
  if (v > 1024) return (v / 1024).toFixed(1) + ' KB'
  return v + ' B'
}

async function restore(id) {
  try {
    await api.restoreTrash(id)
    ElMessage.success('已恢复')
    await load()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

async function purge(id) {
  try {
    await ElMessageBox.confirm(
      '彻底删除后不可恢复（文件会被真正移除），确定吗？',
      '彻底删除',
      { type: 'error', confirmButtonText: '彻底删除', cancelButtonText: '取消' },
    )
  } catch (e) {
    return // 用户点了取消
  }
  try {
    await api.deleteTrash(id)
    ElMessage.success('已彻底删除')
    await load()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

onMounted(load)
// 维护要点：
// 1. 「恢复」= 把文件放回原位并重建索引；「彻底删」= 真删，不可逆，两个按钮的文案别混；
// 2. 回收站里的 items 是批次（一次删除可能包含多个文件），不是单文件；
// 3. 过期自动清理由后端定时任务做，页面不负责。
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">回收站</h3>
      <div class="toolbar">
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <span class="muted">删除先进回收站（可恢复），过期才真删 —— 防误删也防勒索软件</span>
      </div>
    </div>

    <div class="card">
      <el-table v-if="items.length" :data="items" size="small">
        <el-table-column prop="id" label="批次" width="200" />
        <el-table-column prop="op" label="操作" width="140" />
        <el-table-column prop="user" label="用户" width="90" />
        <el-table-column prop="ts" label="时间" width="170" />
        <el-table-column prop="note" label="备注" show-overflow-tooltip />
        <el-table-column label="操作" width="180">
          <template #default="{ row }">
            <el-button size="small" @click="restore(row.id)">恢复</el-button>
            <el-button size="small" type="danger" @click="purge(row.id)">彻底删</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="回收站是空的" :image-size="64" />
    </div>
  </div>
</template>
