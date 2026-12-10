<script setup>
// 用量（从 legacy 迁移）：按天花费 + 调用明细 + 按阶段/供应商汇总。
// 数据来自 usage.db（真实扣费），不是估算。
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'

const spend = ref(null)
const usage = ref([])
const msg = ref('')

const days = computed(() => (spend.value && spend.value.daily && spend.value.daily.days) || [])
const today = computed(() => (spend.value && spend.value.daily && spend.value.daily.today) || 0)
const total = computed(() => days.value.reduce((a, d) => a + Number(d.amount || 0), 0))
const calls = computed(() => days.value.reduce((a, d) => a + Number(d.calls || 0), 0))

const byStage = computed(() => {
  const m = {}
  for (const r of usage.value) {
    const k = r.stage || 'other'
    const c = Number(r.cost_micro || 0) / 1e6
    m[k] = m[k] || { yuan: 0, n: 0 }
    m[k].yuan += c
    m[k].n += 1
  }
  return Object.entries(m).sort((a, b) => b[1].yuan - a[1].yuan)
})

const micro = (m) => (Number(m || 0) / 1e6).toFixed(4)

async function load() {
  msg.value = ''
  try {
    const [s, u] = await Promise.all([api.spend(), api.usage()])
    spend.value = s
    usage.value = (u && (u.rows || u.items)) || []
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

onMounted(load)
</script>

<template>
  <section id="view-usage">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">用量与成本</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
        <a class="ghost" style="margin-left: 8px" href="/api/usage/export.xlsx" target="_blank">导出 Excel</a>
      </div>
      <div class="stat-row">
        <div class="stat"><span class="muted">今日</span><b>¥{{ Number(today).toFixed(2) }}</b></div>
        <div class="stat"><span class="muted">最近 {{ days.length }} 天</span><b>¥{{ total.toFixed(2) }}</b></div>
        <div class="stat"><span class="muted">调用次数</span><b>{{ calls }}</b></div>
        <div class="stat"><span class="muted">单次均价</span><b>¥{{ calls ? (total / calls).toFixed(4) : '0' }}</b></div>
      </div>
      <p class="muted">{{ msg || '数据来自 usage.db 的真实扣费记录；未知金额的调用不计入（不拿上限估算）。' }}</p>
    </div>

    <div class="panel">
      <h2>按天</h2>
      <table v-if="days.length" class="tbl">
        <thead><tr><th>日期</th><th>调用</th><th>金额（¥）</th><th>均值（¥/次）</th></tr></thead>
        <tbody>
          <tr v-for="d in days" :key="d.date">
            <td>{{ d.date }}</td>
            <td>{{ d.calls }}</td>
            <td>{{ Number(d.amount || 0).toFixed(4) }}</td>
            <td class="muted">{{ d.calls ? (Number(d.amount) / Number(d.calls)).toFixed(4) : '0' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">还没有记账数据</p>
    </div>

    <div class="panel">
      <h2>按阶段</h2>
      <table v-if="byStage.length" class="tbl">
        <thead><tr><th>阶段</th><th>调用</th><th>金额（¥）</th></tr></thead>
        <tbody>
          <tr v-for="[k, v] in byStage" :key="k">
            <td>{{ k }}</td>
            <td>{{ v.n }}</td>
            <td>{{ v.yuan.toFixed(4) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">暂无明细</p>
    </div>

    <div class="panel">
      <h2>最近调用</h2>
      <div class="scroll-box" style="max-height: 480px; overflow: auto">
        <table class="tbl">
          <thead><tr><th>时间</th><th>项目</th><th>阶段</th><th>供应商</th><th>模型</th><th>镜</th><th>金额（¥）</th></tr></thead>
          <tbody>
            <tr v-for="r in usage" :key="r.id">
              <td class="muted">{{ (r.ts || '').replace('T', ' ') }}</td>
              <td>{{ r.project || '' }}</td>
              <td>{{ r.stage || '' }}</td>
              <td>{{ r.provider || '' }}</td>
              <td class="muted" style="font-size: 11px">{{ r.model || '' }}</td>
              <td>{{ r.shot || '' }}</td>
              <td>{{ micro(r.cost_micro) }}</td>
            </tr>
            <tr v-if="!usage.length"><td colspan="7" class="muted">暂无记录</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
