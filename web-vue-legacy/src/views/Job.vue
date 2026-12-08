<script setup>
// 进度页（从 legacy 迁移）：任务标题/状态/进度条/阶段条 + 阶段明细 + 成本 + 实时日志 +
// 多集结果 + 任务队列 + 最近任务。轮询 2 秒，任务进入终态就停。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'

const route = useRoute()
const router = useRouter()

const STAGES = ['script', 'image', 'video', 'audio', 'bgm', 'edit', 'report']
const STAGE_CN = {
  script: '剧本', image: '出图', video: '视频', audio: '配音',
  bgm: 'BGM', edit: '初剪', report: '报表',
}
const STATUS_CN = {
  done: '已完成', running: '进行中', queued: '排队中', failed: '失败',
  cancelled: '已取消', stale: '已中断', pending: '等待人工', degraded: '降级',
}

const job = ref(null)
const queue = ref(null)
const jobs = ref([])
const err = ref('')
let timer = null

// ---------- 派生数据 ----------
const title = computed(() => {
  const j = job.value
  if (!j) return '任务进度'
  const chs = j.chapters || [j.chapter]
  return chs.length > 1
    ? `${j.project} · 第 ${chs[0]}-${chs[chs.length - 1]} 集（共 ${chs.length} 集）`
    : `${j.project} · 第 ${j.chapter} 集`
})

const statusCls = computed(() => {
  const s = job.value && job.value.status
  if (s === 'done') return 'ok'
  if (s === 'failed') return 'err'
  if (['running', 'pending'].includes(s)) return 'warn'
  return ''
})

const pct = computed(() => {
  const p = (job.value && job.value.progress) || { done: 0, total: 1 }
  return p.total ? Math.round((p.done / p.total) * 100) : 0
})

const eta = computed(() => {
  const j = job.value
  if (!j) return ''
  const p = j.progress || { done: 0, total: 1 }
  let s = ''
  if (j.elapsed) {
    s = `已用 ${Math.round(j.elapsed)} 秒`
    if (j.status === 'running' && p.done > 0) {
      const per = j.elapsed / p.done
      s += ` · 预计还需 ${Math.max(0, Math.round(per * (p.total - p.done)))} 秒`
    }
  }
  if (j.finished_at) s += ` · 完成于 ${j.finished_at.slice(11)}`
  return s
})

const stagePills = computed(() => {
  const j = job.value
  if (!j) return []
  const cur = j.stage || ''
  const doneAll = j.status === 'done'
  const times = j.stage_times || {}
  return STAGES.map((s) => {
    let cls = ''
    if (doneAll) cls = 'done'
    else if (s === cur) cls = 'now'
    else {
      const i = STAGES.indexOf(s), c = STAGES.indexOf(cur)
      if (c >= 0 && i < c) cls = 'done'
    }
    return { s, cls, label: STAGE_CN[s], t: times[s] ? ` ${times[s]}s` : '' }
  })
})

const stageRows = computed(() => {
  const j = job.value
  if (!j) return []
  const cur = j.stage || ''
  const doneAll = j.status === 'done'
  const times = j.stage_times || {}
  const byStage = j.by_stage || {}
  return STAGES.map((s) => {
    const info = byStage[s] || {}
    let st = '待开始', cls = ''
    if (doneAll) { st = '完成'; cls = 'ok' }
    else if (s === cur) { st = '进行中'; cls = 'warn' }
    else {
      const i = STAGES.indexOf(s), c = STAGES.indexOf(cur)
      if (c >= 0 && i < c) { st = '完成'; cls = 'ok' }
    }
    const doneN = info.done || 0
    const badN = (info.degraded || 0) + (info.failed || 0)
    return {
      s, label: STAGE_CN[s], st, cls, doneN, badN,
      time: times[s] ? times[s].toFixed(1) + 's' : '',
    }
  })
})

const costLines = computed(() => {
  const c = (job.value && job.value.cost) || {}
  if (!c.total_min_yuan) return []
  const lines = [{ label: '已知合计', val: c.total_min_yuan + ' 元' }]
  if (c.unknown_count) {
    lines.push({ label: '未知项', val: c.unknown_count + ' 次', warn: true })
    lines.push({ label: '区间上限', val: c.total_max_yuan + ' 元' })
  }
  for (const [k, v] of Object.entries(c.by_stage || {})) {
    lines.push({ label: STAGE_CN[k] || k, val: v + ' 元', dim: true })
  }
  return lines
})

const logEvents = computed(() => ((job.value && job.value.events) || []).slice(-30))

const chapterRows = computed(() => {
  const j = job.value
  if (!j) return []
  const rows = j.results || []
  const doneSet = new Set(rows.map((r) => r.chapter))
  const pending = (j.chapters || []).filter((c) => !doneSet.has(c))
  const out = rows.map((r) => ({
    chapter: r.chapter,
    cls: r.ok ? 'ok' : (r.todos ? 'warn' : 'err'),
    st: r.ok ? '完成' : (r.todos ? '有降级' : '失败'),
    cost: ((r.cost || {}).total_min_yuan) || '—',
    todos: r.todos || 0,
  }))
  pending.forEach((c) => out.push({ chapter: c, cls: '', st: '等待中', cost: '—', todos: '—' }))
  return out
})

const showChapters = computed(() => {
  const j = job.value
  if (!j) return false
  const total = (j.chapters || []).length
  return total > 1 || (j.results || []).length > 0
})

// ---------- 加载 ----------
function endpointBase() {
  return '/api/jobs/'
}

async function loadJobById(id) {
  if (!id) return null
  try {
    return await api.job(id)
  } catch (e) {
    err.value = '读取任务失败：' + e.message
    return null
  }
}

function terminal(status) {
  return ['done', 'failed', 'cancelled', 'stale', 'pending'].includes(status)
}

function startPoll() {
  stopPoll()
  if (!job.value) return
  timer = setInterval(async () => {
    if (document.hidden) return // 页面在后台就不打后端（和旧版一致）
    try {
      const j = await api.job(job.value.id)
      job.value = j
      if (terminal(j.status)) {
        stopPoll()
        await Promise.all([loadQueue(), loadJobs()])
      }
    } catch (e) {
      stopPoll()
    }
  }, 2000)
}

function stopPoll() {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}

async function loadQueue() {
  try {
    queue.value = await api.queue()
  } catch (e) {
    queue.value = null
  }
}

async function loadJobs() {
  try {
    jobs.value = await api.jobs(20)
  } catch (e) {
    jobs.value = []
  }
}

async function switchJob(id) {
  const j = await loadJobById(id)
  if (!j) return
  job.value = j
  err.value = ''
  startPoll()
  router.replace({ path: '/job', query: { job: j.id } })
}

async function cancelJob() {
  if (!job.value) return
  try {
    const r = await api.cancelJob(job.value.id)
    err.value = r.message || '已取消'
  } catch (e) {
    err.value = '取消失败：' + e.message
  }
}

async function cancelQueued(id) {
  try {
    await api.cancelJob(id)
    await loadQueue()
    await loadJobs()
  } catch (e) {
    err.value = '取消失败：' + e.message
  }
}

function openResult() {
  if (job.value && job.value.project) {
    router.push({ path: '/chapter', query: { project: job.value.project, chapter: job.value.chapter } })
  }
}

function openLogs() {
  if (!job.value) return
  router.push({ path: '/logs', query: { project: job.value.project, chapter: job.value.chapter } })
}

function goChapter(ch) {
  if (job.value) router.push({ path: '/chapter', query: { project: job.value.project, chapter: ch } })
}

onMounted(async () => {
  // 首页「开始生成」跳过来会带 ?job=xxx；没有就从最近任务里取最新一条
  const qid = route.query.job
  let initial = qid ? await loadJobById(String(qid)) : null
  if (!initial) {
    await loadJobs()
    if (jobs.value.length) initial = await loadJobById(jobs.value[0].id)
  }
  if (initial) {
    job.value = initial
    startPoll()
  }
  await Promise.all([loadQueue(), loadJobs()])
})

onBeforeUnmount(stopPoll)
</script>

<template>
  <section id="view-job">
    <div class="panel">
      <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 6px">
        <h2 style="margin: 0">{{ title }}</h2>
        <span class="chip" :class="statusCls">{{ job ? (STATUS_CN[job.status] || job.status) : '—' }}</span>
        <span class="muted" style="margin-left: auto; font-size: 11px">{{ job ? 'ID ' + job.id : '' }}</span>
      </div>
      <p class="muted">{{ err || (job && job.error ? '错误：' + job.error : '') || (job ? '' : '还没有任务') }}</p>

      <div style="display: flex; align-items: baseline; gap: 10px; margin: 18px 0 8px">
        <span style="font-size: 26px; font-weight: 600">{{ pct }}%</span>
        <span class="muted">{{ eta }}</span>
      </div>
      <div class="bar" style="height: 10px"><i :style="{ width: pct + '%' }"></i></div>

      <div class="stages">
        <span v-for="p in stagePills" :key="p.s" :class="p.cls">{{ p.label }}{{ p.t }}</span>
      </div>

      <div style="margin-top: 16px; display: flex; gap: 10px; flex-wrap: wrap">
        <button class="ghost" :disabled="!job || !['queued', 'running'].includes(job.status)" @click="cancelJob">取消任务</button>
        <button class="ghost" :disabled="!job || (!job.has_video && !(job.results || []).length)" @click="openResult">看成片</button>
        <button class="ghost" :disabled="!job" @click="openLogs">看日志</button>
      </div>
    </div>

    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">任务队列</h2>
        <span class="muted" style="margin-left: 10px">{{ queue ? `运行中 ${queue.running_count} / 同时最多 ${queue.max_concurrent} · 排队 ${queue.queued_count}` : '' }}</span>
        <button class="ghost" style="margin-left: auto" @click="loadQueue">刷新</button>
      </div>
      <p v-if="!queue || (!queue.running.length && !queue.queued.length)" class="muted">队列为空，没有任务在跑</p>
      <table v-else class="tbl">
        <thead>
          <tr><th style="width: 70px">位置</th><th>任务</th><th style="width: 90px">状态</th><th style="width: 70px">进度</th><th style="width: 70px"></th></tr>
        </thead>
        <tbody>
          <tr v-for="j in queue.running" :key="j.id">
            <td><span class="chip ok">运行</span></td>
            <td><b>{{ j.title }}</b></td>
            <td class="muted">{{ STAGE_CN[j.stage] || j.stage || '准备中' }}</td>
            <td>{{ Math.round(((j.progress || {}).done || 0) / (((j.progress || {}).total) || 1) * 100) }}%</td>
            <td><button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="switchJob(j.id)">查看</button></td>
          </tr>
          <tr v-for="j in queue.queued" :key="j.id">
            <td><b style="color: var(--warn)">第 {{ j.queue_position }} 位</b></td>
            <td>{{ j.title }}</td>
            <td><span class="chip">排队中</span></td>
            <td class="muted">—</td>
            <td><button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="cancelQueued(j.id)">取消</button></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="flex2">
      <div class="col">
        <div class="panel">
          <h2>各阶段进度</h2>
          <table class="tbl">
            <thead><tr><th>阶段</th><th>状态</th><th>完成</th><th>耗时</th></tr></thead>
            <tbody>
              <tr v-for="r in stageRows" :key="r.s">
                <td>{{ r.label }}</td>
                <td><span class="chip" :class="r.cls">{{ r.st }}</span></td>
                <td>
                  <template v-if="r.doneN">{{ r.doneN }} <span v-if="r.badN" class="chip warn">{{ r.badN }} 异常</span></template>
                  <span v-else class="muted">—</span>
                </td>
                <td class="muted">{{ r.time || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="showChapters" class="panel">
          <h2>各集结果</h2>
          <table class="tbl">
            <thead><tr><th>集</th><th>状态</th><th>成本(元)</th><th>待办</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in chapterRows" :key="r.chapter">
                <td>第 {{ r.chapter }} 集</td>
                <td><span class="chip" :class="r.cls">{{ r.st }}</span></td>
                <td class="muted">{{ r.cost }}</td>
                <td class="muted">{{ r.todos }}</td>
                <td><button v-if="r.st !== '等待中'" class="ghost" style="padding: 3px 10px; font-size: 12px" @click="goChapter(r.chapter)">查看</button></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div class="col">
        <div class="panel">
          <h2>成本</h2>
          <p v-if="!costLines.length" class="muted">暂无记录</p>
          <div v-for="l in costLines" :key="l.label + l.val" class="cost-line">
            <span :class="{ muted: l.dim }">{{ l.label }}</span>
            <b v-if="l.label === '已知合计'">{{ l.val }}</b>
            <span v-else :class="{ warn: l.warn }">{{ l.val }}</span>
          </div>
        </div>
        <div class="panel">
          <h2>实时日志</h2>
          <p v-if="!logEvents.length" class="muted">暂无日志</p>
          <div v-else style="max-height: 220px; overflow: auto; font-family: Consolas, monospace; font-size: 12px; line-height: 1.7">
            <div v-for="(e, i) in logEvents" :key="i"
                 :style="{ color: e.status === 'failed' ? 'var(--err)' : (e.status === 'degraded' ? 'var(--warn)' : 'var(--dim)') }">
              {{ (e.ts || '').slice(11) }} [{{ STAGE_CN[e.stage] || e.stage || '-' }}]{{ e.shot != null ? '#' + e.shot : '' }}
              {{ e.status }}<template v-if="e.cost_si"> {{ (e.cost_si / 10000).toFixed(4) }}元</template>
              {{ e.detail ? '· ' + e.detail : '' }}
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>最近任务 <span class="muted" style="font-size: 12px">（点行可切换）</span></h2>
      <table class="tbl">
        <thead><tr><th>项目</th><th>集</th><th>状态</th><th>阶段</th><th>耗时</th><th>创建时间</th></tr></thead>
        <tbody>
          <tr v-for="j in jobs" :key="j.id" style="cursor: pointer" @click="switchJob(j.id)">
            <td>{{ j.project }}</td>
            <td>{{ j.chapter }}</td>
            <td>
              <span class="chip" :class="j.status === 'done' ? 'ok' : (j.status === 'failed' ? 'err' : (['running', 'pending'].includes(j.status) ? 'warn' : ''))">
                {{ j.status === 'queued' && j.queue_position ? '排队第' + j.queue_position + '位' : (STATUS_CN[j.status] || j.status) }}
              </span>
            </td>
            <td class="muted">{{ STAGE_CN[j.stage] || j.stage || '—' }}</td>
            <td class="muted">{{ j.elapsed ? Math.round(j.elapsed) + 's' : '—' }}</td>
            <td class="muted">{{ (j.created_at || '').replace('T', ' ') }}</td>
          </tr>
          <tr v-if="!jobs.length"><td colspan="6" class="muted">还没有任务</td></tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
