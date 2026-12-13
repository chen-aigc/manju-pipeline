<script setup>
// 章节页：成片信息（大小/分辨率/时长/4K/成本）+ 播放器 + 阶段记录 + 一键重跑。
// 数据来自 /api/projects/{name}/{chapter}。
// 注意：cost.known_yuan 对老数据可能是 0（当时没按单价记账），真实扣费看日志页/账单页。
import { ref, computed, onMounted } from 'vue'
import { ElMessageBox } from 'element-plus'
import { usePolling } from '../resilience'
import { api } from '../api'
import { stageLabel, providerLabel } from '../labels'

const projects = ref([])
const name = ref('')
const chapter = ref(1)
const detail = ref(null)
const loading = ref(false)
const err = ref('')

const projectName = (p) => (typeof p === 'string' ? p : p.name || '')

// 阶段记录里的 provider / status / action 都是后端 id，这里翻成人话
const PROVIDER_CN = {
  consistency: '一致性检查',
  none: '不配乐',
  library: '本地曲库',
  simple: '简单合成',
  pack: '素材包',
  auto_cut: '自动剪辑',
  lipsync: '口型同步',
  null: '不生成（用静态图）',
  doubao: '豆包',
  deepseek: 'DeepSeek',
  jimeng: '即梦',
  kling: '可灵',
  hailuo: '海螺',
  ark: '火山方舟 TTS',
  volc: '火山语音',
  edge: 'Edge TTS',
  synth: '程序合成',
  rhythm: '节奏剪辑',
  ffmpeg: '本地 ffmpeg',
  manual: '人工',
  mock: '测试用',
  blender: 'Blender',
}
const STATUS_CN = { ok: '成功', degraded: '降级', failed: '失败', skipped: '跳过' }
const ACTION_CN = { generate: '生成', retry: '重试', choose: '选用', delete: '删除', archive: '归档' }

const providerCn = (v) => PROVIDER_CN[v] || providerLabel(v) || '—'
const statusCn = (v) => STATUS_CN[v] || v || '—'
const statusType = (v) => (v === 'ok' ? 'success' : v === 'failed' ? 'danger' : v === 'degraded' ? 'warning' : 'info')
const actionCn = (v) => ACTION_CN[v] || v || '—'

// amount_si 单位是「丝」（1 元 = 1e6），后端 to_yuan 同口径
const money = (si) => (Number(si || 0) / 1e6).toFixed(4)

// 82.7 秒 → 82.7 秒（1:22）——两个都给，一眼能换算又有精确值
function durText(sec) {
  const v = Number(sec || 0)
  if (!v) return '—'
  const m = Math.floor(v / 60)
  const s = Math.round(v % 60)
  return `${v.toFixed(1)} 秒（${m}:${String(s).padStart(2, '0')}）`
}

// 720x1280 → 720 × 1280（竖屏）；不知道方向时只显示尺寸
function sizeText2(w, h) {
  const W = Number(w || 0)
  const H = Number(h || 0)
  if (!W || !H) return '—'
  const dir = H > W ? '竖屏' : W > H ? '横屏' : '方形'
  return `${W} × ${H}（${dir}）`
}

// 阶段记录按「阶段 × 实现 × 状态」聚合成几行；明细再展开看
const summaryRows = computed(() => {
  const recs = (detail.value && detail.value.records) || []
  const m = new Map()
  for (const r of recs) {
    const key = [r.stage || '', r.provider || '', r.status || ''].join('|')
    const cur = m.get(key) || { stage: r.stage, provider: r.provider, status: r.status, n: 0, si: 0 }
    cur.n += 1
    cur.si += Number(r.amount_si || 0)
    m.set(key, cur)
  }
  return Array.from(m.values())
})

const recordRows = computed(() => ((detail.value && detail.value.records) || []).slice(-100).reverse())

const costZero = computed(() => {
  const c = (detail.value && detail.value.cost) || {}
  const recs = (detail.value && detail.value.records) || []
  return recs.length > 0 && Number(c.known_si || 0) === 0
})

async function loadProjects() {
  try {
    const p = await api.projects()
    projects.value = Array.isArray(p) ? p : p.projects || []
    if (projects.value.length) name.value = projectName(projects.value[0])
  } catch (e) {
    err.value = e.message
  }
}

async function load() {
  if (!name.value) return
  loading.value = true
  err.value = ''
  try {
    detail.value = await api.chapterDetail(name.value, chapter.value)
  } catch (e) {
    err.value = e.message
    detail.value = null
  } finally {
    loading.value = false
  }
}

async function retry() {
  try {
    await ElMessageBox.confirm(
      `重跑《${name.value}》第 ${chapter.value} 集？会重新生成未完成的环节（会产生模型调用费用）。`,
      '重跑本章',
      { type: 'warning', confirmButtonText: '重跑', cancelButtonText: '取消' },
    )
  } catch (e) {
    return
  }
  try {
    await api.retryChapter(name.value, chapter.value)
    err.value = ''
    await load()
  } catch (e) {
    err.value = e.message
  }
}

function sizeText(bytes) {
  const n = Number(bytes || 0)
  if (!n) return '—'
  if (n > 1024 * 1024 * 1024) return (n / 1024 / 1024 / 1024).toFixed(2) + ' GB'
  return Math.round(n / 1024 / 1024) + ' MB'
}

onMounted(async () => {
  await loadProjects()
  await load()
})

// 章节详情自动刷新（5 秒）：跑任务时阶段/进度会变，靠手点刷新不现实
usePolling(() => load(), 5000)

// 维护要点：
// 1. 「重跑这一集」是昂贵操作（可能几十块），必须二次确认，别写自动触发；
// 2. 分辨率/时长由后端 ffmpeg 探测（之前因相对导入写错恒为 0，已修）；
// 3. 成本列按 amount_si（丝，1 元 = 1e6）换算；summary 为 0 且有条目时提示「未按单价记账」。
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">章节详情</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-input-number v-model="chapter" :min="1" :max="99" @change="load" />
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-button @click="retry">重跑这一集</el-button>
      </div>

      <el-empty v-if="!detail && !loading" description="没有这一集的数据" :image-size="72" />
      <template v-else-if="detail">
        <div class="detail-grid">
          <div class="detail-item"><span class="muted">成片</span><b>{{ detail.video ? '已生成' : '未生成' }}</b></div>
          <div class="detail-item"><span class="muted">大小</span><b>{{ sizeText(detail.video_size) }}</b></div>
          <div class="detail-item"><span class="muted">时长</span><b>{{ durText(detail.video_duration) }}</b></div>
          <div class="detail-item"><span class="muted">分辨率</span><b>{{ sizeText2(detail.video_w, detail.video_h) }}</b></div>
          <div class="detail-item">
            <span class="muted">清晰度</span>
            <b>{{ detail.is_4k ? (detail.upscaled ? '4K（上采样）' : '4K 原生') : '1080p 及以下' }}</b>
          </div>
          <div class="detail-item">
            <span class="muted">成本</span>
            <b>¥{{ (detail.cost && detail.cost.known_yuan) || '0.00' }}</b>
            <div v-if="costZero" class="muted" style="font-size: 11px; margin-top: 2px">该集未按单价记账</div>
          </div>
        </div>

        <div v-if="detail.video_url" style="margin-top: 16px">
          <video :src="detail.video_url" controls style="width: 100%; max-width: 560px; border-radius: 12px; background: #000" />
        </div>
      </template>
    </div>

    <div class="card">
      <h3 class="section-title">
        阶段记录
        <span class="muted" style="font-size: 12px; font-weight: 400">
          （共 {{ (detail && detail.records && detail.records.length) || 0 }} 条，先按「阶段 / 实现 / 状态」汇总）
        </span>
      </h3>
      <el-table v-if="summaryRows.length" :data="summaryRows" size="small">
        <el-table-column label="阶段" width="110">
          <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
        </el-table-column>
        <el-table-column label="实现" width="200">
          <template #default="{ row }">{{ providerCn(row.provider) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusCn(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="n" label="条数" width="90" />
        <el-table-column label="成本(¥)" width="110">
          <template #default="{ row }">{{ money(row.si) }}</template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="暂无阶段记录" :image-size="64" />

      <el-collapse v-if="recordRows.length" style="margin-top: 12px">
        <el-collapse-item :title="`展开明细（最近 ${recordRows.length} 条，倒序）`">
          <el-table :data="recordRows" size="small" max-height="360">
            <el-table-column label="阶段" width="100">
              <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
            </el-table-column>
            <el-table-column label="实现" width="180">
              <template #default="{ row }">{{ providerCn(row.provider) }}</template>
            </el-table-column>
            <el-table-column label="动作" width="90">
              <template #default="{ row }">{{ actionCn(row.action) }}</template>
            </el-table-column>
            <el-table-column label="镜头" width="80">
              <template #default="{ row }">{{ row.shot == null ? '—' : '#' + row.shot }}</template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag :type="statusType(row.status)" size="small">{{ statusCn(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="成本(¥)" width="100">
              <template #default="{ row }">{{ money(row.amount_si) }}</template>
            </el-table-column>
          </el-table>
        </el-collapse-item>
      </el-collapse>
    </div>
  </div>
</template>
