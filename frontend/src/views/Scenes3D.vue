<script setup>
// 3D 场景页：Blender 可用性诊断 + 场景清单 + 渲染参数 + 预检查/渲染。
// 数据：GET /api/3d/scenes（可用性、Blender 路径、场景列表、renderer 列表）
//      POST /api/3d/render（dry_run=true 只校验；否则真渲染到项目章节目录）
// 说明：这台机器没装 Blender 时页面不能报错，要把「为什么不可用、怎么配」讲清楚。
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const info = ref(null)
const renderers = ref([])
const scenes = ref([])
const projects = ref([])
const projectsErr = ref('')
const msg = ref('')
const busy = ref(false)
const result = ref(null)
const current3d = ref('')

// 渲染参数（对齐后端 payload；默认竖屏 1080×1920 / 24fps / 3 秒）
const form = ref({
  scene_path: '',
  scene_name: '',
  project: '',
  chapter: 1,
  out_name: '3d',
  width: 1080,
  height: 1920,
  fps: 24,
  duration: 3,
  samples: 64,
  engine: 'BLENDER_EEVEE',
  transparent: true,
  move: 'static', // static / push / pull / pan
  lens: 50,
})

const RES_PRESETS = [
  { label: '竖屏 1080×1920', w: 1080, h: 1920 },
  { label: '横屏 1920×1080', w: 1920, h: 1080 },
  { label: '方形 1080×1080', w: 1080, h: 1080 },
  { label: '竖屏 720×1280（快）', w: 720, h: 1280 },
]
const ENGINES = ['BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT', 'CYCLES']
const MOVES = [
  ['static', '静止（单帧机位，最快）'],
  ['push', '推近（由远到近）'],
  ['pull', '拉远（由近到远）'],
  ['pan', '横移（左到右）'],
]

const available = computed(() => !!(info.value && info.value.available))
// 真正能不能渲染，取决于「设置里的 3D 实现」：Blender 可用，或明确选了 placeholder
const canRender = computed(() => available.value || current3d.value === 'placeholder')
const frameCount = computed(() => Math.max(1, Math.round(Number(form.value.duration || 3) * Number(form.value.fps || 24))))

// 把「运镜模式」翻译成后端要的相机关键帧。
// 为什么只给 4 种预设：手写关键帧对非技术同事太重；这 4 种覆盖 90% 的分镜需求。
function buildCamera() {
  const fps = Number(form.value.fps || 24)
  const dur = Number(form.value.duration || 3)
  const total = Math.max(1, Math.round(dur * fps))
  const last = total - 1
  const lens = Number(form.value.lens || 50)
  const kf = []
  if (form.value.move === 'static') {
    kf.push({ frame: 0, location: [0, -5, 3], rotation: [70, 0, 0], lens })
  } else if (form.value.move === 'push') {
    kf.push({ frame: 0, location: [0, -8, 3], rotation: [70, 0, 0], lens: Math.max(20, lens - 15) })
    kf.push({ frame: last, location: [0, -4, 3], rotation: [70, 0, 0], lens })
  } else if (form.value.move === 'pull') {
    kf.push({ frame: 0, location: [0, -4, 3], rotation: [70, 0, 0], lens })
    kf.push({ frame: last, location: [0, -8, 3], rotation: [70, 0, 0], lens: Math.max(20, lens - 15) })
  } else if (form.value.move === 'pan') {
    kf.push({ frame: 0, location: [-3, -5, 3], rotation: [70, 0, 0], lens })
    kf.push({ frame: last, location: [3, -5, 3], rotation: [70, 0, 0], lens })
  }
  return { name: form.value.move, fps, duration_sec: dur, keyframes: kf }
}

function payload(dry) {
  return {
    scene_path: form.value.scene_path,
    scene_name: form.value.scene_name || 'scene',
    camera: buildCamera(),
    spec: {
      width: Number(form.value.width),
      height: Number(form.value.height),
      fps: Number(form.value.fps),
      samples: Number(form.value.samples),
      engine: form.value.engine,
      transparent: form.value.transparent,
    },
    project: form.value.project || undefined,
    chapter: Number(form.value.chapter || 1),
    out_name: form.value.out_name || '3d',
    dry_run: !!dry,
  }
}

async function load() {
  msg.value = ''
  projectsErr.value = ''
  try {
    const d = await api.scenes3d()
    info.value = d
    renderers.value = d.renderers || []
    scenes.value = d.scenes || []
    if (scenes.value.length && !form.value.scene_path) pickScene(scenes.value[0])
  } catch (e) {
    msg.value = '读取 3D 场景失败：' + e.message
  }
  // 当前用哪个 3D 实现（blender / placeholder）——渲染走的是设置里的全局值，
  // 不在这一页选，所以要把它显示出来，否则用户不知道点了渲染会发生什么。
  try {
    const s = await api.settings()
    current3d.value = (s.values && s.values.SCENE3D_PROVIDER) || ''
  } catch (e) {
    current3d.value = ''
  }
  try {
    const p = await api.projects()
    projects.value = Array.isArray(p) ? p : p.projects || []
    if (projects.value.length && !form.value.project) {
      form.value.project = typeof projects.value[0] === 'string' ? projects.value[0] : projects.value[0].name
    }
  } catch (e) {
    projectsErr.value = '项目列表读取失败：' + e.message
  }
}

// 一键切到 placeholder：没装 Blender 时也能把「参数 → 帧 → 预览」跑通
async function usePlaceholder() {
  try {
    await api.saveSettings({ SCENE3D_PROVIDER: 'placeholder' })
    await load()
    ElMessage.success('已切到 placeholder：渲染会产出纯色渐变帧（不是真 3D）')
  } catch (e) {
    msg.value = '切换失败：' + e.message
  }
}

function pickScene(s) {
  form.value.scene_path = s.path
  form.value.scene_name = s.name
}

// 后端返回的是磁盘绝对路径（…/projects/<项目>/chapter_00X/3d/<out>/frames/xxx.png），
// 浏览器预览要换成 /media/<项目>/<相对路径>。拿不到 projects/ 这一段就当没有预览。
function mediaUrl(absPath) {
  if (!absPath) return ''
  const p = String(absPath).replace(/\\/g, '/')
  const m = p.match(/\/projects\/(.+)$/)
  if (!m) return ''
  return '/media/' + m[1].split('/').map(encodeURIComponent).join('/')
}

// 结果里如果只有帧目录，就用第一帧当预览图
const firstFrame = computed(() => {
  const r = result.value
  if (!r || r.dry) return ''
  const dir = r.frames_dir
  if (!dir) return ''
  return mediaUrl(dir + '/frame_0000.png')
})

function applyPreset(p) {
  form.value.width = p.w
  form.value.height = p.h
}

async function dryRun() {
  if (!form.value.scene_path) {
    msg.value = '先选一个场景（.blend 文件）'
    return
  }
  busy.value = true
  result.value = null
  try {
    const r = await api.render3d(payload(true))
    result.value = { dry: true, ...r }
    ElMessage.success('参数合法：' + r.frames + ' 帧 / ' + r.resolution)
  } catch (e) {
    msg.value = '校验失败：' + e.message
  } finally {
    busy.value = false
  }
}

async function renderNow() {
  if (!form.value.scene_path) {
    msg.value = '先选一个场景（.blend 文件）'
    return
  }
  if (!canRender.value) {
    msg.value = '当前 3D 实现不可用：装 Blender，或点上面的「切到 placeholder 跑通流程」。'
    return
  }
  const ok = window.confirm(
    `渲染 ${frameCount.value} 帧（${form.value.width}×${form.value.height} / ${form.value.engine}）\n` +
    `输出到《${form.value.project || '未选项目'}》第 ${form.value.chapter} 集的 ${form.value.out_name}/ 目录。\n\n确定开始？`
  )
  if (!ok) return
  busy.value = true
  result.value = null
  try {
    const r = await api.render3d(payload(false))
    result.value = r
    ElMessage.success('渲染完成：' + (r.video || r.frames_dir || '已输出'))
  } catch (e) {
    msg.value = '渲染失败：' + e.message
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <el-alert v-if="msg" :title="msg" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <!-- 可用性诊断 -->
    <div class="card">
      <h3 class="section-title">Blender 状态</h3>
      <div class="toolbar">
        <el-button :loading="busy" @click="load">刷新</el-button>
        <el-tag :type="available ? 'success' : 'warning'" size="small">
          {{ available ? '可用' : '不可用' }}
        </el-tag>
        <el-tag v-for="r in renderers" :key="r.name" :type="r.available ? 'success' : 'info'" size="small">
          {{ r.name }}{{ r.available ? '' : '（不可用）' }}
        </el-tag>
        <el-tag v-if="current3d" type="info" size="small">当前实现：{{ current3d }}</el-tag>
        <el-button v-if="!available" size="small" @click="usePlaceholder">切到 placeholder 跑通流程</el-button>
      </div>
      <el-descriptions :column="1" border size="small" style="margin-top: 10px">
        <el-descriptions-item label="Blender 可执行文件">
          <span style="font-family: Consolas, monospace; font-size: 12px">{{ (info && info.blender_exe) || '未配置' }}</span>
        </el-descriptions-item>
        <el-descriptions-item label="诊断信息">
          {{ (info && info.note) || '—' }}
        </el-descriptions-item>
      </el-descriptions>
      <p v-if="!available" class="muted" style="margin-top: 10px">
        配置方法：下载 Blender 4.2 解压到 <code>_tools\blender\</code>，
        或在「设置」里把 <code>BLENDER_EXE</code> 指到 <code>blender.exe</code> 后重启服务。
        2D 漫剧不需要 3D，这一页只在要做 3D 镜头时才用得上。
        <br>
        只想先把出片链路跑通：去「设置」把 <code>3D 场景</code> 切到 <code>placeholder</code>
        （纯色渐变占位，能验证 frames → 视频，但不是真实 3D 画面）。
      </p>
    </div>

    <!-- 场景清单 -->
    <div class="card">
      <h3 class="section-title">场景（{{ scenes.length }}）</h3>
      <el-table v-if="scenes.length" :data="scenes" size="small">
        <el-table-column prop="name" label="场景名" width="200" />
        <el-table-column prop="path" label="文件路径" show-overflow-tooltip />
        <el-table-column label="操作" width="110">
          <template #default="{ row }">
            <el-button size="small" @click="pickScene(row)">用这个</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="assets/scenes/ 下没有 .blend 场景文件" :image-size="64" />
    </div>

    <!-- 渲染参数 -->
    <div class="card">
      <h3 class="section-title">渲染参数</h3>
      <el-form label-width="120px" style="max-width: 900px">
        <el-form-item label="场景">
          <el-input v-model="form.scene_path" placeholder=".blend 文件绝对路径" style="max-width: 520px" />
        </el-form-item>
        <el-form-item label="分辨率">
          <el-select :model-value="form.width + 'x' + form.height" style="width: 230px" @change="(v) => { const p = RES_PRESETS.find(x => x.w + 'x' + x.h === v); if (p) applyPreset(p) }">
            <el-option v-for="p in RES_PRESETS" :key="p.label" :label="p.label" :value="p.w + 'x' + p.h" />
          </el-select>
          <span class="muted" style="margin-left: 10px">{{ form.width }} × {{ form.height }}</span>
        </el-form-item>
        <el-form-item label="帧率 / 时长">
          <el-input-number v-model="form.fps" :min="12" :max="60" :step="1" />
          <span class="muted" style="margin: 0 6px">fps</span>
          <el-input-number v-model="form.duration" :min="0.5" :max="30" :step="0.5" />
          <span class="muted" style="margin-left: 6px">秒 → 共 {{ frameCount }} 帧</span>
        </el-form-item>
        <el-form-item label="运镜">
          <el-select v-model="form.move" style="width: 230px">
            <el-option v-for="[v, label] in MOVES" :key="v" :label="label" :value="v" />
          </el-select>
          <span class="muted" style="margin-left: 10px">焦距</span>
          <el-input-number v-model="form.lens" :min="18" :max="120" :step="1" size="small" style="margin-left: 6px" />
        </el-form-item>
        <el-form-item label="引擎 / 采样">
          <el-select v-model="form.engine" style="width: 230px">
            <el-option v-for="e in ENGINES" :key="e" :label="e" :value="e" />
          </el-select>
          <el-input-number v-model="form.samples" :min="8" :max="512" :step="8" size="small" style="margin-left: 10px" />
          <el-checkbox v-model="form.transparent" style="margin-left: 14px">透明背景</el-checkbox>
        </el-form-item>
        <el-form-item label="输出到">
          <el-select v-model="form.project" placeholder="项目" style="width: 200px">
            <el-option v-for="p in projects" :key="typeof p === 'string' ? p : p.name" :label="typeof p === 'string' ? p : p.name" :value="typeof p === 'string' ? p : p.name" />
          </el-select>
          <span class="muted" style="margin: 0 6px">第</span>
          <el-input-number v-model="form.chapter" :min="1" :max="99" />
          <span class="muted" style="margin: 0 6px">集 →</span>
          <el-input v-model="form.out_name" style="width: 120px" />
        </el-form-item>
      </el-form>
      <div class="toolbar">
        <el-button :loading="busy" @click="dryRun">预检查（不渲染）</el-button>
        <el-button type="primary" :loading="busy" :disabled="!canRender" @click="renderNow">开始渲染</el-button>
        <span v-if="!canRender" class="muted">3D 实现不可用，渲染按钮已禁用</span>
        <span v-else-if="!available" class="muted">当前用 placeholder 渲染（纯色渐变，不是真实 3D）</span>
      </div>
      <p v-if="projectsErr" class="muted">{{ projectsErr }}</p>
    </div>

    <!-- 结果 -->
    <div v-if="result" class="card">
      <h3 class="section-title">结果</h3>
      <div v-if="result.dry" class="muted">
        参数合法：{{ result.frames }} 帧 · {{ result.resolution }} · {{ result.engine }} · 场景 {{ result.scene }}
      </div>
      <template v-else>
        <div class="detail-grid" style="margin-bottom: 12px">
          <div class="detail-item"><span class="muted">帧数</span><b>{{ result.frames || '—' }}</b></div>
          <div class="detail-item"><span class="muted">时长</span><b>{{ result.duration || '—' }} 秒</b></div>
          <div class="detail-item"><span class="muted">引擎</span><b>{{ (result.data && result.data.engine) || form.engine }}</b></div>
          <div class="detail-item"><span class="muted">视频</span><b>{{ result.video ? '已合成' : '仅帧序列' }}</b></div>
        </div>
        <p v-if="result.data && result.data.note" class="muted">{{ result.data.note }}</p>
        <div v-if="firstFrame" style="margin-bottom: 10px">
          <div class="muted" style="font-size: 12px; margin-bottom: 6px">首帧预览</div>
          <el-image :src="firstFrame" :preview-src-list="[firstFrame]" fit="contain"
                    style="max-width: 240px; border-radius: 10px; border: 1px solid #ebeef5" />
        </div>
        <div class="muted" style="font-size: 12px; line-height: 1.8">
          <div>帧目录：<code>{{ result.frames_dir || '—' }}</code></div>
          <div>视频：<code>{{ result.video || '（本次只有帧序列，未合成视频）' }}</code></div>
        </div>
      </template>
    </div>
  </div>
</template>
