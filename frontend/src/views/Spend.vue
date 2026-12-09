<script setup>
// 账单页：usage.db 的真实扣费（今日/近 N 天/调用数/单次均价 + 逐条明细）。
// 数据来自 /api/spend 和 /api/usage。
// 与 spend.json 的区别：这里只统计查得到真实金额的调用，不拿上限估算。

import { ref, onMounted, computed } from 'vue'
import { api } from '../api'

const spend = ref(null)
const usage = ref([])
const loading = ref(false)
const err = ref('')

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [s, u] = await Promise.all([api.spend(), api.usage(50)])
    spend.value = s
    usage.value = (u && (u.rows || u.items)) || []
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

const days = computed(() => (spend.value && spend.value.daily && spend.value.daily.days) || [])
const today = computed(() => (spend.value && spend.value.daily && spend.value.daily.today) || 0)
const total = computed(() => days.value.reduce((acc, d) => acc + Number(d.amount || 0), 0))
const calls = computed(() => days.value.reduce((acc, d) => acc + Number(d.calls || 0), 0))

// 账本里金额存的是「微元」（1 元 = 1e6），整数累加避免浮点误差；
// 展示时才除以 1e6，并固定 4 位小数（视频一秒 ¥0.0002 这种量级才看得见）。
function micro(m) {
  return (Number(m || 0) / 1000000).toFixed(4)
}

onMounted(load)
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">成本账本</h3>
      <div class="toolbar">
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <span class="muted">数据来自 usage.db（真实调用扣费），不是估算</span>
      </div>
      <div class="detail-grid">
        <div class="detail-item"><span class="muted">今日</span><b>¥{{ Number(today).toFixed(2) }}</b></div>
        <div class="detail-item"><span class="muted">最近 {{ days.length }} 天</span><b>¥{{ total.toFixed(2) }}</b></div>
        <div class="detail-item"><span class="muted">调用次数</span><b>{{ calls }}</b></div>
        <div class="detail-item"><span class="muted">单次均价</span><b>¥{{ calls ? (total / calls).toFixed(4) : '0' }}</b></div>
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">按天</h3>
      <el-table v-if="days.length" :data="days" size="small">
        <el-table-column prop="date" label="日期" width="130" />
        <el-table-column prop="calls" label="调用" width="100" />
        <el-table-column label="金额（¥）">
          <template #default="{ row }">{{ Number(row.amount || 0).toFixed(4) }}</template>
        </el-table-column>
        <el-table-column label="均值（¥/次）" width="140">
          <template #default="{ row }">
            {{ row.calls ? (Number(row.amount) / Number(row.calls)).toFixed(4) : '0' }}
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="还没有记账数据" :image-size="64" />
    </div>

    <div class="card">
      <h3 class="section-title">最近调用（真实扣费记录）</h3>
      <el-table v-if="usage.length" :data="usage" size="small" max-height="520">
        <el-table-column prop="ts" label="时间" width="160" />
        <el-table-column prop="project" label="项目" width="120" />
        <el-table-column prop="stage" label="环节" width="90" />
        <el-table-column prop="provider" label="供应商" width="110" />
        <el-table-column prop="model" label="模型" show-overflow-tooltip />
        <el-table-column prop="shot" label="镜" width="70" />
        <el-table-column label="金额（¥）" width="110">
          <template #default="{ row }">{{ micro(row.cost_micro) }}</template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="暂无调用记录" :image-size="64" />
    </div>
  </div>
</template>
