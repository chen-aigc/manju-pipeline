<script setup>
// 电台页：把脚本渲染成一期带 BGM 的音频节目（电台/播客形态）。
// 数据：/api/radio/providers（可用渲染器）、/api/radio/schema（字段与音色）、
//      POST /api/radio/render（dry_run=true 只校验并估时长，否则真渲染到项目目录）。
// 和漫剧的关系：同一套插件/编排能力，只是产物是音频而不是成片；用得少就留在这里不占导航首选位。
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const providers = ref([])
const schema = ref({ fields: {}, segment_kinds: {}, voice_options: [] })
const projects = ref([])
const project = ref('')
const chapter = ref(1)
const outName = ref('radio')
const busy = ref(false)
const result = ref(null)
const msg = ref('')

// 一期节目 = 标题/主播/音色/垫乐 + 若干段（口播/垫乐/音效/静默）
const script = ref({
  title: '第 1 期',
  host: '主播',
  voice: 'zh-CN-XiaoxiaoNeural',
  bgm: '',
  bgm_volume: 0.25,
  segments: [{ kind: 'speech', text: '' }],
})

const KIND_CN = computed(() => schema.value.segment_kinds || {})
const voiceOptions = computed(() => schema.value.voice_options || [])
const fieldLabels = computed(() => schema.value.fields || {})

const estimated = computed(() => {
  // 前端粗估：口播按 4 字/秒，静默按 duration，垫乐/音效不计（真实时长以后端 dry_run 为准）
  let sec = 0
  for (const s of script.value.segments) {
    if (s.kind === 'speech') sec += (String(s.text || '').length || 0) / 4
    else if (s.kind === 'silence') sec += Number(s.duration || 0)
  }
  return Math.round(sec * 10) / 10
})


// schema.fields 里是「字段名 → 人话描述」，拿来做 placeholder / 小字提示，
// 而不是塞进 el-form 的 label（长描述会把标签列撑成两行）。
function fieldDesc(key) {
  return (fieldLabels.value && fieldLabels.value[key]) || ''
}

function addSegment(kind = 'speech') {
  const seg = { kind }
  if (kind === 'speech') seg.text = ''
  if (kind === 'silence') seg.duration = 1
  if (kind === 'music' || kind === 'sfx') seg.music = ''
  script.value.segments.push(seg)
}

function removeSegment(i) {
  script.value.segments.splice(i, 1)
}

function moveSegment(i, delta) {
  const j = i + delta
  const arr = script.value.segments
  if (j < 0 || j >= arr.length) return
  const [x] = arr.splice(i, 1)
  arr.splice(j, 0, x)
}

async function loadAll() {
  msg.value = ''
  try {
    const [p, s, projs] = await Promise.all([
      api.radioProviders(),
      api.radioSchema(),
      api.projects(),
    ])
    providers.value = p.providers || []
    schema.value = s || {}
    projects.value = Array.isArray(projs) ? projs : projs.projects || []
    if (projects.value.length) project.value = typeof projects.value[0] === 'string' ? projects.value[0] : projects.value[0].name
    if (script.value.voice && !voiceOptions.value.some((v) => v.id === script.value.voice)) {
      script.value.voice = voiceOptions.value.length ? voiceOptions.value[0].id : script.value.voice
    }
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

async function dryRun() {
  busy.value = true
  result.value = null
  try {
    const r = await api.radioRender({ script: script.value, dry_run: true })
    result.value = { dry: true, ...r }
    ElMessage.success('校验通过，预估 ' + r.estimated_duration + ' 秒')
  } catch (e) {
    msg.value = '校验失败：' + e.message
  } finally {
    busy.value = false
  }
}

async function renderNow() {
  if (!project.value) {
    msg.value = '先选项目：渲染产物会落到该项目的章节目录'
    return
  }
  if (!window.confirm(`渲染这一期到《${project.value}》第 ${chapter.value} 集的 ${outName.value}/ 目录？`)) return
  busy.value = true
  result.value = null
  try {
    const r = await api.radioRender({
      script: script.value,
      project: project.value,
      chapter: Number(chapter.value) || 1,
      out_name: outName.value || 'radio',
    })
    result.value = r
    ElMessage.success('渲染完成：' + (r.audio || '已输出'))
  } catch (e) {
    msg.value = '渲染失败：' + e.message
  } finally {
    busy.value = false
  }
}

onMounted(loadAll)
// 维护要点：
// 1. 渲染产物落到 projects/<项目>/chapter_00X/<子目录>/，所以「渲染这一期」必须先选项目；
//    只校验（dry_run）不需要项目，因为它不落盘。
// 2. 音色列表来自后端 schema.voice_options，别在前端写死 —— 换 TTS 供应商时列表会变。
// 3. 前端只做「口播 4 字/秒」的粗估；真实时长以后端 dry_run 返回的 estimated_duration 为准，
//    两者差得远说明语速/静音段配置有问题。
// 4. 分段顺序会影响成片节奏，上移下移按钮直接操作数组，别改成「拖拽库」—— 依赖越少越好。
</script>

<template>
  <div>
    <el-alert v-if="msg" :title="msg" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">电台 / 播客渲染</h3>
      <div class="toolbar">
        <el-button :loading="busy" @click="loadAll">刷新</el-button>
        <el-tag v-for="p in providers" :key="p.name" :type="p.available ? 'success' : 'info'" size="small">
          {{ p.name }}{{ p.available ? '' : '（不可用）' }}
        </el-tag>
        <span class="muted">预估时长 ≈ {{ estimated }} 秒（口播按 4 字/秒粗估，准确值用「校验」）</span>
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">节目信息</h3>
      <el-form label-width="96px" style="max-width: 720px">
        <el-form-item label="节目标题">
          <el-input v-model="script.title" :placeholder="fieldDesc('title')" />
        </el-form-item>
        <el-form-item label="主播名">
          <el-input v-model="script.host" :placeholder="fieldDesc('host')" />
        </el-form-item>
        <el-form-item label="音色">
          <el-select v-model="script.voice" style="width: 340px">
            <el-option v-for="v in voiceOptions" :key="v.id" :label="`${v.desc}（${v.id}）`" :value="v.id" />
          </el-select>
          <div class="muted" style="font-size: 12px; margin-top: 4px">{{ fieldDesc('voice') }}</div>
        </el-form-item>
        <el-form-item label="垫乐文件">
          <el-input v-model="script.bgm" placeholder="留空 = 不垫乐；填项目内音乐文件路径" />
        </el-form-item>
        <el-form-item label="垫乐音量">
          <el-slider v-model="script.bgm_volume" :min="0" :max="1" :step="0.05" style="max-width: 340px" />
          <span class="muted" style="font-size: 12px; margin-left: 8px">{{ script.bgm_volume }}</span>
        </el-form-item>
      </el-form>
    </div>

    <div class="card">
      <h3 class="section-title">分段（{{ script.segments.length }}）</h3>
      <div class="toolbar">
        <el-button size="small" @click="addSegment('speech')">+ 口播</el-button>
        <el-button size="small" @click="addSegment('music')">+ 垫乐段</el-button>
        <el-button size="small" @click="addSegment('sfx')">+ 音效</el-button>
        <el-button size="small" @click="addSegment('silence')">+ 静默</el-button>
      </div>
      <div v-for="(s, i) in script.segments" :key="i" style="border-top: 1px solid #f0f2f5; padding: 10px 0">
        <div class="toolbar">
          <el-select v-model="s.kind" size="small" style="width: 160px">
            <el-option v-for="(desc, kind) in KIND_CN" :key="kind" :label="`${kind}（${desc}）`" :value="kind" />
          </el-select>
          <span class="muted">#{{ i + 1 }}</span>
          <el-button size="small" text @click="moveSegment(i, -1)">↑</el-button>
          <el-button size="small" text @click="moveSegment(i, 1)">↓</el-button>
          <el-button size="small" type="danger" text @click="removeSegment(i)">删除</el-button>
        </div>
        <el-input v-if="s.kind === 'speech'" v-model="s.text" type="textarea" :rows="2" placeholder="口播文本" style="margin-top: 6px" />
        <div v-if="s.kind === 'silence'" style="margin-top: 6px">
          <span class="muted">静默秒数：</span>
          <el-input-number v-model="s.duration" :min="0.2" :max="60" :step="0.5" size="small" />
        </div>
        <div v-if="s.kind === 'music' || s.kind === 'sfx'" style="margin-top: 6px; display: flex; gap: 8px">
          <el-input v-model="s.music" placeholder="音频文件路径" size="small" />
          <el-input-number v-if="s.kind === 'music'" v-model="s.volume" :min="0" :max="1" :step="0.05" size="small" />
        </div>
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">输出</h3>
      <div class="toolbar">
        <span class="muted">项目</span>
        <el-select v-model="project" style="width: 180px">
          <el-option v-for="p in projects" :key="typeof p === 'string' ? p : p.name" :label="typeof p === 'string' ? p : p.name" :value="typeof p === 'string' ? p : p.name" />
        </el-select>
        <span class="muted">集</span>
        <el-input-number v-model="chapter" :min="1" :max="99" />
        <span class="muted">子目录</span>
        <el-input v-model="outName" style="width: 140px" />
      </div>
      <div class="toolbar">
        <el-button :loading="busy" @click="dryRun">校验 + 估时长</el-button>
        <el-button type="primary" :loading="busy" @click="renderNow">渲染这一期</el-button>
      </div>
      <div v-if="result" class="muted" style="margin-top: 10px">
        <div v-if="result.dry">校验通过：{{ result.segments }} 段，预估 {{ result.estimated_duration }} 秒</div>
        <template v-else>
          <div>音频：{{ result.audio || '-' }}</div>
          <div>字幕：{{ result.subtitle || '-' }}</div>
          <div>时长：{{ result.duration || '-' }} 秒，段数：{{ result.segments }}</div>
        </template>
      </div>
    </div>
  </div>
</template>
