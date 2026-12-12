<script setup>
// 首页（从 legacy 单文件迁移）：统计条 / 环境提示 / 新建剧集 / 费用预估 / 我的项目 / 最近任务。
// 数据与交互规则逐条对应旧版，只是把 document.querySelector 的写法换成 ref + 模板。
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'

const router = useRouter()

// ---------- 状态 ----------
const stats = ref({ projects: 0, chapters: 0, videos: 0, cost_yuan: '0.0000' })
const envMsgs = ref([])

const newName = ref('')
const newChapter = ref(1)
const newCount = ref(1)
const newShots = ref(40)
const newTopic = ref('')
const startHint = ref('')
const submitting = ref(false)

// 引擎选择：折叠区，只对本次任务生效；留空 = 用设置页默认值
const engineOpen = ref(false)
const engines = ref({ script: [], image: [], video: [], tts: [], bgm: [], edit: [] })
const engineDefaults = ref({})
const enginePick = ref({ script: '', image: '', video: '', tts: '', bgm: '', edit: '' })

// 费用预估：tier 决定用哪套引擎 + 分辨率，其余参数由输入框给
const TIERS = {
  local: { image: 'comfyui', video: 'null', tts: 'edge', resolution: '1080p' },
  jimeng_mini: { image: 'openai_image', video: 'jimeng', tts: 'edge', resolution: '720p' },
  '720p': { image: 'openai_image', video: 'kling', tts: 'edge', resolution: '720p' },
  '1080p': { image: 'openai_image', video: 'kling', tts: 'volc', resolution: '1080p' },
  '4k': { image: 'openai_image', video: 'kling', tts: 'volc', resolution: '4k' },
  '4k_up': { image: 'comfyui', video: 'null', tts: 'edge', resolution: '4k' },
}
const tier = ref('1080p')
const estShots = ref(40)
const estSeconds = ref(3)
const estWaste = ref(25)
const est = ref(null) // {items, total_yuan, low_yuan, high_yuan, ...}
const estError = ref('')
const estTotalSec = ref('')

const projects = ref([])
const recent = ref([])
const projError = ref('')

// ---------- 展示辅助 ----------
const STATUS_CN = {
  done: '已完成', running: '进行中', queued: '排队中', failed: '失败',
  cancelled: '已取消', stale: '已中断', pending: '等待人工', degraded: '降级',
}
function statusCls(s) {
  if (s === 'done') return 'ok'
  if (s === 'failed') return 'err'
  if (['running', 'pending'].includes(s)) return 'warn'
  return ''
}
const engineSummary = computed(() => {
  const picked = Object.entries(enginePick.value).filter(([, v]) => v)
  if (!picked.length) return '（用设置页的默认值）'
  return picked.map(([k, v]) => `${k}=${v}`).join(' · ')
})

// ---------- 加载 ----------
async function loadStats() {
  try {
    stats.value = await api.stats()
  } catch (e) {
    /* 统计拉不到不该让整页报错 */
  }
}

async function loadEnv() {
  try {
    const h = await api.health()
    const msgs = []
    if (!h.comfyui) {
      msgs.push('本地画图服务（ComfyUI）未启动 —— 会自动用占位图，画面不好看（双击 D:\\ComfyUI\\启动ComfyUI.bat）')
    }
    if (!h.llm) msgs.push('大模型 API Key 未配置 —— 剧本无法生成')
    envMsgs.value = msgs
  } catch (e) {
    /* 忽略 */
  }
}

async function loadEngines() {
  try {
    const s = await api.settings()
    const provs = s.providers || {}
    const values = s.values || {}
    const next = { ...engines.value }
    for (const kind of Object.keys(next)) {
      next[kind] = provs[kind] || []
      engineDefaults.value[kind] = values[kind.toUpperCase() + '_PROVIDER'] || ''
    }
    engines.value = next
  } catch (e) {
    /* 忽略：没有引擎选项也能提交（用默认值） */
  }
}

async function loadProjects() {
  projError.value = ''
  try {
    projects.value = await api.projects()
  } catch (e) {
    projError.value = '读取失败：' + e.message
    projects.value = []
  }
}

async function loadRecent() {
  try {
    recent.value = await api.jobs(4)
  } catch (e) {
    recent.value = []
  }
}

// ---------- 费用预估 ----------
let estTimer = null
async function runEstimate() {
  const body = {
    ...TIERS[tier.value],
    shots: Number(estShots.value) || 40,
    seconds: Number(estSeconds.value) || 3,
    waste: Number(estWaste.value) || 0,
  }
  try {
    const r = await api.estimate(body)
    est.value = r
    estError.value = ''
    estTotalSec.value = '成片约 ' + Math.round((r.total_seconds / 60) * 10) / 10 + ' 分钟'
  } catch (e) {
    estError.value = '算不出来：' + e.message
    est.value = null
  }
}
function scheduleEstimate() {
  clearTimeout(estTimer)
  estTimer = setTimeout(runEstimate, 250)
}

// 镜头数两个输入框联动（新建剧集 ↔ 费用预估）
watch(newShots, (v) => {
  estShots.value = v || 40
})

// ---------- 操作 ----------
const TEMPLATES = [
  ['修仙逆袭', '废柴赘婿林越被妻子当众退婚，羞辱中觉醒签到系统，第一天签到得到一把锈蚀断剑，夜里一位神秘老者找上门来。', '修仙赘婿'],
  ['都市异能', '都市小职员意外获得读心术，在董事会上看穿所有人的算计，一步步反杀。', '都市读心'],
  ['悬疑推理', '雨夜，刑警在废弃厂房发现一具尸体，现场只留下一枚旧怀表，钟表停在多年前的一场大火。', '雨夜怀表'],
  ['古风复仇', '十年前灭门惨案，唯一幸存的少年隐姓埋名归来，以琴师身份进入仇人府邸。', '琴师归来'],
]
function useTemplate(tpl) {
  newTopic.value = tpl[1]
  if (!newName.value) newName.value = tpl[2]
}

function resetEngines() {
  enginePick.value = { script: '', image: '', video: '', tts: '', bgm: '', edit: '' }
}

async function startJob() {
  const name = newName.value.trim()
  if (!name) {
    startHint.value = '先填剧名'
    return
  }
  const shotsRaw = Number(newShots.value)
  const shots = Math.max(4, Math.min(200, Number.isFinite(shotsRaw) && shotsRaw > 0 ? Math.round(shotsRaw) : 40))
  newShots.value = shots
  const startCh = Math.max(1, Number(newChapter.value) || 1)
  const count = Math.max(1, Math.min(30, Number(newCount.value) || 1))

  if (count > 1) {
    const ok = window.confirm(
      `将连续生成《${name}》第 ${startCh} 到 ${startCh + count - 1} 集，共 ${count} 集。\n` +
      `按每集 ${shots} 个镜头估算，可能要跑很久。\n\n确定开始吗？`
    )
    if (!ok) return
  }

  submitting.value = true
  startHint.value = count > 1 ? `提交中…（${count} 集 × ${shots} 镜头）` : `提交中…（${shots} 个镜头）`
  try {
    const providers = {}
    for (const [k, v] of Object.entries(enginePick.value)) if (v) providers[k] = v
    const body = { project: name, chapter: startCh, count, topic: newTopic.value.trim(), target_shots: shots }
    if (Object.keys(providers).length) body.providers = providers
    const job = await api.createJob(body)
    startHint.value = ''
    // 旧版提交后跳到「进度」页并开始轮询；这里同样跳过去（进度页后续再把轮询接上）
    router.push({ path: '/job', query: { job: job.job_id || job.id || '' } })
  } catch (e) {
    startHint.value = '提交失败：' + e.message
  } finally {
    submitting.value = false
  }
}

function openChapter(name, ch) {
  router.push({ path: '/chapter', query: { project: name, chapter: ch } })
}

function coverStyle(p) {
  const cov = p.cover_thumb || p.cover
  return cov ? { backgroundImage: `url('${cov}')` } : {}
}

onMounted(async () => {
  loadEngines()
  await Promise.all([loadStats(), loadEnv(), loadProjects(), loadRecent()])
  runEstimate()
})
</script>

<template>
  <section id="view-home">
    <div class="hero">
      <div class="hero-text">
        <h2>一句话，出一集漫剧</h2>
        <p>填个剧名和剧情，剩下的交给系统：剧本 → 分镜 → 画面 → 配音 → 成片</p>
      </div>
      <div class="stat-row" style="flex: 0 0 420px">
        <div class="stat"><b>{{ stats.projects }}</b><span>项目</span></div>
        <div class="stat"><b>{{ stats.chapters }}</b><span>集数</span></div>
        <div class="stat"><b>{{ stats.videos }}</b><span>成片</span></div>
        <div class="stat"><b>{{ stats.cost_yuan }}</b><span>累计花费(元)</span></div>
      </div>
    </div>

    <div v-if="envMsgs.length" class="panel">
      <div class="muted">
        <div v-for="m in envMsgs" :key="m" style="color: var(--warn)">⚠️ {{ m }}</div>
        <div style="margin-top: 6px; font-size: 12px">去「设置」页检查</div>
      </div>
    </div>

    <div class="panel">
      <h2>新建剧集</h2>
      <div class="row">
        <div style="flex: 1.2">
          <label>剧名</label>
          <input v-model="newName" placeholder="例如：修仙赘婿">
        </div>
        <div style="flex: 0 0 96px">
          <label>起始集</label>
          <input v-model.number="newChapter" type="number" value="1" min="1">
        </div>
        <div style="flex: 0 0 110px">
          <label>连续生成</label>
          <input v-model.number="newCount" type="number" value="1" min="1" max="30">
        </div>
        <div style="flex: 0 0 190px">
          <label>镜头数</label>
          <div class="shot-box">
            <input v-model.number="newShots" type="number" min="4" max="200" step="1" class="shot-num">
            <input v-model.number="newShots" type="range" min="10" max="120" step="5" class="shot-range">
          </div>
        </div>
      </div>

      <label>剧情（一句话或一段，越具体越好）</label>
      <textarea v-model="newTopic" rows="3" placeholder="废柴赘婿觉醒签到系统，第一章发现断剑，被老者找上门……"></textarea>

      <div style="margin-top: 10px; display: flex; gap: 8px; flex-wrap: wrap; align-items: center">
        <span class="muted" style="font-size: 12px">试试模板：</span>
        <button v-for="t in TEMPLATES" :key="t[0]" class="ghost" @click="useTemplate(t)">{{ t[0] }}</button>
      </div>

      <div style="margin-top: 14px">
        <div style="display: flex; align-items: center; gap: 8px; cursor: pointer" @click="engineOpen = !engineOpen">
          <span style="font-size: 13px; font-weight: 600">引擎选择</span>
          <span class="muted" style="font-size: 11px">{{ engineSummary }}</span>
          <span class="muted" style="font-size: 11px; margin-left: auto">{{ engineOpen ? '▾' : '▸' }}</span>
        </div>
        <div v-if="engineOpen" style="margin-top: 10px; background: #f8f9fa; border-radius: 6px; padding: 12px">
          <div class="muted" style="font-size: 11px; margin-bottom: 10px">
            不选就沿用「设置」页的默认引擎。这里只对本次任务生效。
          </div>
          <div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px">
            <div v-for="(label, kind) in { script: '写剧本', image: '画图', video: '做视频', tts: '配音', bgm: '背景音乐', edit: '剪辑' }" :key="kind">
              <label style="font-size: 11px">{{ label }}</label>
              <select v-model="enginePick[kind]">
                <option value="">（默认：{{ engineDefaults[kind] || '未设置' }}）</option>
                <option v-for="o in engines[kind]" :key="o" :value="o">{{ o }}</option>
              </select>
            </div>
          </div>
          <div style="margin-top: 10px; display: flex; gap: 8px">
            <button class="ghost" style="font-size: 12px" @click="resetEngines">全部用默认</button>
          </div>
        </div>
      </div>

      <div style="margin-top: 16px; display: flex; gap: 12px; align-items: center">
        <button class="primary" :disabled="submitting" @click="startJob">开始生成</button>
        <span class="muted">{{ startHint }}</span>
      </div>
    </div>

    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 12px">
        <h2 style="margin: 0">费用预估</h2>
        <span class="muted" style="margin-left: 10px; font-size: 12px">跑之前先看要花多少，不用试错</span>
      </div>

      <div class="tier-row">
        <button v-for="(label, key) in { local: '全本地', jimeng_mini: '即梦 Mini', '720p': '可灵 720p', '1080p': '可灵 1080p', '4k': '4K 原生', '4k_up': '4K 上采样' }"
                :key="key" class="tier" :class="{ on: tier === key }"
                @click="tier = key; runEstimate()">
          <b>{{ label }}</b>
        </button>
      </div>

      <div class="row" style="margin-top: 12px">
        <div style="flex: 0 0 110px">
          <label>镜头数</label>
          <input v-model.number="estShots" type="number" min="1" max="500" @input="scheduleEstimate">
        </div>
        <div style="flex: 0 0 110px">
          <label>每镜秒数</label>
          <input v-model.number="estSeconds" type="number" min="1" max="15" step="0.5" @input="scheduleEstimate">
        </div>
        <div style="flex: 0 0 110px">
          <label>废片率 %</label>
          <input v-model.number="estWaste" type="number" min="0" max="100" step="5" @input="scheduleEstimate">
        </div>
        <div style="display: flex; align-items: flex-end">
          <span class="muted" style="font-size: 12px">{{ estTotalSec }}</span>
        </div>
      </div>

      <div style="margin-top: 14px">
        <p v-if="estError" class="muted">{{ estError }}</p>
        <template v-else-if="est">
          <div v-for="it in est.items" :key="it.label" class="est-line">
            <span class="lbl">{{ it.label }}</span>
            <span class="det">{{ it.detail }}<b v-if="it.estimate" style="color: var(--warn)"> 估值</b></span>
            <span class="val">{{ it.yuan ? it.yuan.toFixed(2) : '免费' }}</span>
          </div>
          <div class="est-total">
            <span class="big">{{ est.total_yuan }} 元</span>
            <span class="sub">约 {{ est.per_second_yuan }} 元/秒成片</span>
          </div>
          <p v-if="est.has_estimate" class="muted" style="margin-top: 8px; font-size: 12px">
            含估值项，实际可能落在 <b>{{ est.low_yuan }} ~ {{ est.high_yuan }}</b> 元之间；以账单为准
          </p>
          <p v-else class="muted" style="margin-top: 8px; font-size: 12px">
            全部单价来自公开牌价，误差主要看废片率
          </p>
          <p v-if="tier === '4k_up'" style="margin-top: 8px; font-size: 12px; color: var(--warn)">
            ⚠️ 这档是<b>本地超分放大</b>到 4K：文件是真 4K，但细节来自 1080p 上采样。展示可以，别当原生 4K 讲。
          </p>
          <p v-if="tier === '4k'" style="margin-top: 8px; font-size: 12px; color: var(--warn)">
            ⚠️ 这档是可灵原生 4K，需要 KLING_API_KEY；单价 $0.42/秒，且骨骼错误不会因为 4K 变少。
          </p>
          <p v-if="tier === 'jimeng_mini'" style="margin-top: 8px; font-size: 12px; color: var(--warn)">
            ⚠️ 按「设置」里选的即梦模型算。Mini 是最低档画质，但单价 0.26 元/秒，且最短可 4 秒（可灵要 5 秒），短镜头不浪费。
          </p>
        </template>
        <p v-else class="muted">计算中…</p>
      </div>
    </div>

    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 14px">
        <h2 style="margin: 0">我的项目</h2>
        <button class="ghost" style="margin-left: auto" @click="loadStats(); loadProjects()">刷新</button>
      </div>
      <p v-if="projError" class="muted">{{ projError }}</p>
      <p v-else-if="!projects.length" class="muted">还没有项目，上面填个剧名就能开始</p>
      <div v-else class="proj-grid">
        <div v-for="p in projects" :key="p.name" class="pcard">
          <div class="pcover" :style="coverStyle(p)">
            <span class="badge">{{ (p.chapters || []).length ? (p.chapters || []).length + ' 集' : '空' }}</span>
          </div>
          <div class="pbody">
            <div class="pname">{{ p.name }}</div>
            <div class="pmeta">{{ p.characters || 0 }} 个角色 · 更新于 {{ p.updated_at || '—' }}</div>
            <div class="pchips">
              <span
                v-for="c in (p.chapters || [])" :key="c.chapter"
                class="chip" :class="c.pending || c.todos ? 'warn' : (c.video ? 'ok' : '')"
                style="cursor: pointer" @click="openChapter(p.name, c.chapter)"
              >第{{ c.chapter }}集</span>
              <span v-if="!(p.chapters || []).length" class="muted">暂无集数</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>最近任务</h2>
      <table class="tbl">
        <thead>
          <tr><th>项目</th><th>集</th><th>状态</th><th>耗时</th><th>时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="j in recent" :key="j.id">
            <td>{{ j.project }}</td>
            <td>{{ j.chapter }}</td>
            <td><span class="chip" :class="statusCls(j.status)">{{ STATUS_CN[j.status] || j.status }}</span></td>
            <td class="muted">{{ j.elapsed ? Math.round(j.elapsed) + 's' : '—' }}</td>
            <td class="muted">{{ (j.created_at || '').replace('T', ' ') }}</td>
          </tr>
          <tr v-if="!recent.length"><td colspan="5" class="muted">还没有任务</td></tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
