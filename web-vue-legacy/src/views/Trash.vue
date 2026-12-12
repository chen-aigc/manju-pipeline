<script setup>
// 回收站（从 legacy 迁移）：删除批次列表 + 恢复 / 彻底删除 / 清理过期。
// 为什么要有：误删是真实事故，回收站比确认弹窗可靠得多。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const items = ref([])
const stats = ref({})
const msg = ref('')

async function load() {
  msg.value = ''
  try {
    const d = await api.trash()
    items.value = d.items || []
    stats.value = d.stats || {}
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

async function restore(id) {
  try {
    await api.restoreTrash(id)
    msg.value = '已恢复 ' + id
    await load()
  } catch (e) {
    msg.value = '恢复失败：' + e.message
  }
}

async function purge(id) {
  if (!window.confirm(`彻底删除批次 ${id}？此操作不可恢复。`)) return
  try {
    await api.deleteTrash(id)
    msg.value = '已彻底删除 ' + id
    await load()
  } catch (e) {
    msg.value = '删除失败：' + e.message
  }
}

function sizeText(n) {
  const v = Number(n || 0)
  if (v > 1024 * 1024) return (v / 1024 / 1024).toFixed(1) + ' MB'
  if (v > 1024) return Math.round(v / 1024) + ' KB'
  return v + ' B'
}

onMounted(load)
</script>

<template>
  <section id="view-trash">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">回收站</h2>
        <span class="muted" style="margin-left: 10px">
          {{ stats.count || items.length }} 个批次 · 共 {{ sizeText(stats.total_size) }}
        </span>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
      </div>
      <p class="muted">{{ msg || '删除的产物先进回收站，可恢复；过期由后端定时清理。' }}</p>
      <table v-if="items.length" class="tbl">
        <thead>
          <tr><th>批次</th><th>操作</th><th>用户</th><th>时间</th><th>文件数</th><th>说明</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="it in items" :key="it.id">
            <td>{{ it.id }}</td>
            <td>{{ it.op || '-' }}</td>
            <td>{{ it.user || '-' }}</td>
            <td class="muted">{{ (it.ts || '').replace('T', ' ') }}</td>
            <td>{{ (it.items || []).length }}</td>
            <td class="muted">{{ it.note || '' }}</td>
            <td>
              <button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="restore(it.id)">恢复</button>
              <button style="padding: 2px 8px; font-size: 12px; background: #e5484d; color: #fff" @click="purge(it.id)">彻底删</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">回收站是空的</p>
    </div>
  </section>
</template>
