<script setup>
// 资源管理（从 legacy 迁移）：磁盘占用清单 + 清理建议 + 策略。
// 判断口径：后端按 kind（大项目/陈旧项目/临时文件…）给出 safe 等级，页面只负责展示与执行。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const data = ref(null)
const msg = ref('')

async function load() {
  msg.value = ''
  try {
    data.value = await api.resources()
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

async function cleanup() {
  if (!window.confirm('按策略清理可安全删除的文件？删除会先进回收站。')) return
  try {
    const r = await api.resourcesCleanup()
    msg.value = '已清理：' + (r.message || r.freed_mb ? `释放 ${r.freed_mb} MB` : '完成')
    await load()
  } catch (e) {
    msg.value = '清理失败：' + e.message
  }
}

function mb(n) {
  const v = Number(n || 0)
  return v > 1024 ? (v / 1024).toFixed(1) + ' GB' : Math.round(v) + ' MB'
}

onMounted(load)
</script>

<template>
  <section id="view-resources">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">资源管理</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
        <button class="ghost" style="margin-left: 8px" @click="cleanup">按策略清理</button>
      </div>
      <p class="muted">{{ msg || '按「安全等级」标注哪些可以删：safe / aggressive 会在清理时处理，review 需要人工确认。' }}</p>

      <div v-if="data" class="stat-row" style="margin-bottom: 14px">
        <div class="stat"><span class="muted">总占用</span><b>{{ mb(data.total_mb) }}</b></div>
        <div class="stat"><span class="muted">条目</span><b>{{ (data.entries || []).length }}</b></div>
        <div class="stat"><span class="muted">磁盘配额告警</span><b>{{ (data.quota_alerts || []).length }}</b></div>
      </div>

      <table v-if="data && data.entries && data.entries.length" class="tbl">
        <thead><tr><th>类型</th><th>路径</th><th>大小</th><th>安全等级</th><th>原因</th></tr></thead>
        <tbody>
          <tr v-for="e in data.entries" :key="e.path">
            <td>{{ e.kind }}</td>
            <td class="muted" style="font-size: 11px">{{ e.path }}</td>
            <td>{{ mb(e.size_mb) }}</td>
            <td>{{ e.safe }}</td>
            <td class="muted">{{ e.reason }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">没有可清理项</p>
    </div>
  </section>
</template>
