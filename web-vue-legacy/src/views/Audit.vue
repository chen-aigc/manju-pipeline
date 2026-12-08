<script setup>
// 质量审核页（从 legacy 迁移），三块：
// ① 一致性检查（对基准比，相对/绝对两种模式）② 批内聚类离群检测（同角色互相比，中位数+MAD）
// ③ 角色三视图状态（哪些角色拼好了三视图）。
// 三份报告来自不同机制，但都按同一个项目/集选择读。
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapters = ref([])
const chapter = ref(1)

const mode = ref('relative')
const cutoff = ref(0)

const audit = ref(null)        // {exists, stats, shots}
const cluster = ref(null)      // cluster_audit.json
const chars = ref([])          // 角色三视图状态
const meta = ref('')
const clusterMeta = ref('')
const charMeta = ref('')
const msg = ref('')
const running = ref(false)

const projectName = (p) => (typeof p === 'string' ? p : p.name || '')
const okCount = computed(() => ((audit.value && audit.value.stats) || {}).OK || 0)
const warnCount = computed(() => ((audit.value && audit.value.stats) || {}).WARN || 0)
const failCount = computed(() => ((audit.value && audit.value.stats) || {}).FAIL || 0)

const clusterRows = computed(() => {
  const rep = cluster.value
  if (!rep) return []
  const charsObj = rep.characters || {}
  return Object.keys(charsObj).map((n) => {
    const r = charsObj[n] || {}
    const st = r.stats || {}
    const outs = r.outliers || []
    return {
      name: n,
      n: st.n ?? '-',
      median: st.median ?? '-',
      mad: st.mad ?? '-',
      outliers: outs,
      outText: outs.length ? outs.map((o) => `${o.label}(${o.avg_sim})`).join('、') : (r.note || '无'),
      poor: r.group_quality === 'POOR',
    }
  })
})

async function loadProjects() {
  try {
    const p = await api.projects()
    projects.value = Array.isArray(p) ? p : p.projects || []
    if (projects.value.length) {
      name.value = projectName(projects.value[0])
      syncChapters()
    }
  } catch (e) {
    msg.value = '读取项目失败：' + e.message
  }
}

function syncChapters() {
  const p = projects.value.find((x) => projectName(x) === name.value)
  chapters.value = (p && p.chapters) || []
  chapter.value = chapters.value.length ? chapters.value[0].chapter : 1
}

function levelColor(lv) {
  if (lv === 'FAIL') return '#e5484d'
  if (lv === 'WARN') return '#f5a623'
  return '#2f9e44'
}

// 读上次的一致性结果（GET 同一路径，返回 {exists, stats, shots}）
async function loadAuditLast() {
  if (!name.value) return
  meta.value = '读取中…'
  try {
    const d = await api.projectAudit(name.value, chapter.value)
    if (!d.exists) {
      audit.value = null
      meta.value = '还没有审核结果，点「开始审核」跑一次。'
      return
    }
    audit.value = d
    meta.value = `OK: ${okCount.value}   WARN: ${warnCount.value}   FAIL: ${failCount.value}`
  } catch (e) {
    meta.value = '读取失败：' + e.message
  }
}

// 跑一次审核（POST 同路径，带 mode/cutoff）
async function runAudit() {
  if (!name.value) return
  running.value = true
  meta.value = '审核中…'
  try {
    const d = await api.runAudit(name.value, chapter.value, mode.value, Number(cutoff.value) || 0)
    // 后端返回 {report, summary} 或直接 {exists, stats, shots}
    const rep = d.report || d
    audit.value = { stats: rep.stats || {}, shots: rep.shots || [], exists: true }
    meta.value = `OK: ${okCount.value}   WARN: ${warnCount.value}   FAIL: ${failCount.value}`
  } catch (e) {
    meta.value = '失败：' + e.message
  } finally {
    running.value = false
  }
}

async function loadClusterAndChars() {
  if (!name.value) return
  clusterMeta.value = '读取中…'
  charMeta.value = '读取中…'
  try {
    const d = await api.audit(name.value, chapter.value)
    cluster.value = d.cluster || null
    chars.value = d.characters || []
    renderClusterMeta()
    renderCharsMeta()
  } catch (e) {
    clusterMeta.value = '读取失败：' + e.message
    charMeta.value = '读取失败：' + e.message
  }
}

function renderClusterMeta() {
  const rep = cluster.value
  if (!rep) {
    clusterMeta.value = '还没有聚类报告。跑完一集出图后会自动生成 cluster_audit.json。'
    return
  }
  const names = Object.keys(rep.characters || {})
  if (!names.length) {
    clusterMeta.value = '报告里没有角色数据。'
    return
  }
  const total = rep.total_outliers || 0
  const poor = rep.poor_groups || 0
  clusterMeta.value = `共 ${names.length} 个角色，疑似离群 ${total} 镜` + (poor ? `，另有 ${poor} 个角色整组质量不合格` : '')
}

function renderCharsMeta() {
  const list = chars.value
  if (!list.length) {
    charMeta.value = '没有找到角色目录。'
    return
  }
  if (list[0] && list[0].error) {
    charMeta.value = '读取角色失败：' + list[0].error
    return
  }
  const withSheet = list.filter((c) => c.has_sheet).length
  charMeta.value = `共 ${list.length} 个角色，其中 ${withSheet} 个已拼好三视图`
}

function onProjectChange() {
  syncChapters()
  loadAuditLast()
  loadClusterAndChars()
}

function onChapterChange() {
  loadAuditLast()
  loadClusterAndChars()
}

async function runClusterNow() {
  clusterMeta.value = '聚类检测在出图阶段自动执行，正在重新读取报告…'
  await loadClusterAndChars()
}

onMounted(async () => {
  await loadProjects()
  await Promise.all([loadAuditLast(), loadClusterAndChars()])
})
</script>

<template>
  <section id="view-audit">
    <div class="panel">
      <h2>质量审核（一致性检查）</h2>
      <div class="row">
        <div style="flex: 0 0 200px">
          <label>项目</label>
          <select v-model="name" @change="onProjectChange">
            <option v-for="p in projects" :key="projectName(p)" :value="projectName(p)">{{ projectName(p) }}</option>
          </select>
        </div>
        <div style="flex: 0 0 120px">
          <label>集</label>
          <select v-model.number="chapter" @change="onChapterChange">
            <option v-for="c in chapters" :key="c.chapter" :value="c.chapter">第 {{ c.chapter }} 集</option>
          </select>
        </div>
        <div style="flex: 0 0 160px">
          <label>模式</label>
          <select v-model="mode">
            <option value="relative">相对（找离群的）</option>
            <option value="absolute">绝对（按阈值）</option>
          </select>
        </div>
        <div style="flex: 0 0 140px">
          <label>离群比例 / 阈值</label>
          <input v-model.number="cutoff" type="number" step="0.05" min="0">
        </div>
        <div style="display: flex; align-items: flex-end; gap: 8px">
          <button :disabled="running" @click="runAudit">开始审核</button>
          <button class="ghost" @click="loadAuditLast">读上次结果</button>
        </div>
      </div>
      <p class="muted">{{ meta }}<span v-if="msg" style="color: var(--blue)"> · {{ msg }}</span></p>
      <div class="scroll-box" style="max-height: 520px; overflow: auto; margin-top: 10px">
        <table class="tbl">
          <thead>
            <tr><th>镜头</th><th>结论</th><th>中位相似度</th><th>最差</th><th>说明</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in (audit && audit.shots) || []" :key="s.shot_id">
              <td>{{ s.shot_id || s.id || '' }}</td>
              <td :style="{ color: levelColor(s.level), fontWeight: 600 }">{{ s.level }}</td>
              <td>{{ (s.scores && s.scores.median) ?? '-' }}</td>
              <td>{{ (s.scores && s.scores.worst) ?? '-' }}</td>
              <td>{{ (s.notes || []).join('；') }}</td>
            </tr>
            <tr v-if="!(audit && audit.shots && audit.shots.length)">
              <td colspan="5" class="muted">暂无数据</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="panel" style="margin-top: 14px">
      <h2>批内聚类离群检测</h2>
      <p class="muted">
        和上面那个不一样：上面是拿每张图跟基准比，这里是把同一角色的所有镜头放一起互相比，
        找出「和同批角色都不像」的那几镜。判据用中位数 + MAD（不是标准差）——一组正常镜头的标准差太小，
        用它会误报；而真有离群时标准差又会被离群点自己拉大，反而抓不到。
      </p>
      <div class="row">
        <div style="display: flex; align-items: flex-end; gap: 8px">
          <button class="ghost" @click="loadClusterAndChars">读上次结果</button>
          <button class="ghost" @click="runClusterNow">现在跑一次</button>
        </div>
      </div>
      <p class="muted">{{ clusterMeta }}</p>
      <div class="scroll-box" style="max-height: 420px; overflow: auto; margin-top: 10px">
        <table class="tbl">
          <thead>
            <tr><th>角色</th><th>镜数</th><th>中位数</th><th>MAD</th><th>疑似离群</th><th>整组质量</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in clusterRows" :key="r.name">
              <td>{{ r.name }}</td>
              <td>{{ r.n }}</td>
              <td>{{ r.median }}</td>
              <td>{{ r.mad }}</td>
              <td :style="{ color: r.outliers.length ? '#b45309' : '#6b7682' }">{{ r.outText }}</td>
              <td :style="{ color: r.poor ? '#e5484d' : '#2f9e44', fontWeight: 600 }">{{ r.poor ? '不合格' : '正常' }}</td>
            </tr>
            <tr v-if="!clusterRows.length"><td colspan="6" class="muted">暂无数据</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="panel" style="margin-top: 14px">
      <h2>角色三视图状态</h2>
      <p class="muted">
        有正面/侧面/背面时，出图会把三张拼成一张横排图当参考——信息量翻三倍，但仍然只占一个参考图名额。
        实测角色一致度：单张约 70%，严格三视图约 85%。前提是三张图必须同服装、同姿势、同背景，仅角度不同。
      </p>
      <p class="muted">{{ charMeta }}</p>
      <div class="scroll-box" style="max-height: 420px; overflow: auto; margin-top: 10px">
        <table class="tbl">
          <thead><tr><th>角色</th><th>目录</th><th>三视图</th><th>拼图</th></tr></thead>
          <tbody>
            <tr v-for="c in chars" :key="c.name">
              <td>{{ c.name }}</td>
              <td>{{ c.dir || '-' }}</td>
              <td>{{ (c.views || []).join(' / ') || '无' }}</td>
              <td :style="{ color: c.has_sheet ? '#2f9e44' : '#6b7682', fontWeight: 600 }">
                {{ c.has_sheet ? '已拼' : '未拼' }}
              </td>
            </tr>
            <tr v-if="!chars.length"><td colspan="4" class="muted">暂无数据</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
