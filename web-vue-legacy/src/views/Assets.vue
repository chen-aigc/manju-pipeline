<script setup>
// 素材页（从 legacy 迁移）：项目/集选择 → 40 镜素材清单 + 汇总 → 勾选批量操作 → 单镜详情。
// 另含两个快捷操作：整理人工素材（/api/manual/organize）、导出素材包（/api/pack/export）。
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapters = ref([])
const chapter = ref(1)

const data = ref(null)          // /api/assets 返回
const onlyProblem = ref(false)
const selected = ref(new Set())
const meta = ref('')
const msg = ref('')

// 批量操作
const batchOp = ref('redo')
const batchVersion = ref('')
const batchPreview = ref(null)
const batchBusy = ref(false)

// 单镜详情
const detail = ref(null)
const detailErr = ref('')

const shots = computed(() => (data.value && data.value.shots) || [])
const filtered = computed(() => (onlyProblem.value ? shots.value.filter((x) => x.status !== 'ok') : shots.value))
const summary = computed(() => (data.value && data.value.summary) || {})

const allChecked = computed(() => filtered.value.length > 0 && filtered.value.every((x) => selected.value.has(x.index)))
const selectedList = computed(() => Array.from(selected.value).sort((a, b) => a - b))

const projectName = (p) => (typeof p === 'string' ? p : p.name || '')

// ---------- 加载 ----------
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
  const first = chapters.value.length ? chapters.value[0].chapter : 1
  chapter.value = first
}

async function loadAssets() {
  if (!name.value) return
  meta.value = '加载中…'
  msg.value = ''
  try {
    const d = await api.assets(name.value, chapter.value)
    data.value = d
    selected.value = new Set()
    batchPreview.value = null
    meta.value =
      `共 ${d.summary.total} 镜　·　有静帧 ${d.summary.with_still}　·　` +
      `有视频 ${d.summary.with_video}　·　缺失 ${d.summary.missing}　·　` +
      `完整度 ${d.summary.complete_pct}%`
  } catch (e) {
    meta.value = '加载失败：' + e.message
    data.value = null
  }
}

function onProjectChange() {
  syncChapters()
  loadAssets()
}

// ---------- 选择 ----------
function toggleShot(idx, checked) {
  const next = new Set(selected.value)
  if (checked) next.add(idx)
  else next.delete(idx)
  selected.value = next
}

function toggleAll(checked) {
  selected.value = checked ? new Set(filtered.value.map((x) => x.index)) : new Set()
}

// ---------- 批量 ----------
async function previewBatchOp() {
  if (!selectedList.value.length) return
  try {
    batchPreview.value = await api.batchPreview(name.value, chapter.value, {
      op: batchOp.value,
      shots: selectedList.value,
      version: batchVersion.value || '',
    })
  } catch (e) {
    msg.value = '预览失败：' + e.message
  }
}

async function execBatchOp() {
  if (!selectedList.value.length) return
  const opText = batchPreview.value ? batchPreview.value.op_desc : batchOp.value
  const ok = window.confirm(`将对 ${selectedList.value.length} 个镜头执行：${opText}\n\n确定吗？`)
  if (!ok) return
  batchBusy.value = true
  try {
    const r = await api.batchExec(name.value, chapter.value, {
      op: batchOp.value,
      shots: selectedList.value,
      version: batchVersion.value || '',
    })
    msg.value = '已执行：' + (r.message || r.op_desc || '完成')
    batchPreview.value = null
    await loadAssets()
  } catch (e) {
    msg.value = '执行失败：' + e.message
  } finally {
    batchBusy.value = false
  }
}

// ---------- 详情 ----------
async function openDetail(idx) {
  detailErr.value = ''
  detail.value = { index: idx, loading: true }
  try {
    detail.value = await api.assetDetail(name.value, chapter.value, idx)
  } catch (e) {
    detailErr.value = '读取详情失败：' + e.message
    detail.value = null
  }
}

async function restoreVariant(idx, version) {
  try {
    await api.restoreVariant(name.value, chapter.value, idx, version)
    msg.value = `已恢复 #${idx} 到 ${version}`
    await openDetail(idx)
    await loadAssets()
  } catch (e) {
    msg.value = '恢复失败：' + e.message
  }
}

// ---------- 快捷操作 ----------
async function organizeManual() {
  try {
    const r = await api.organizeManual(name.value, chapter.value)
    msg.value = '整理完成：' + (r.message || r.moved_count || '已处理')
    await loadAssets()
  } catch (e) {
    msg.value = '整理失败：' + e.message
  }
}

async function exportPack() {
  try {
    const r = await api.exportPack(name.value, chapter.value)
    msg.value = `素材包已生成：${r.path || r.pack_dir || ''}（${r.seconds ? '用时 ' + r.seconds + ' 秒' : '完成'}）`
  } catch (e) {
    msg.value = '导出失败：' + e.message
  }
}

// 后端给的仍是磁盘绝对路径（D:\...\chapter_001\videos_v2\shot_01.mp4），
// 浏览器要 /media/<项目>/chapter_00X/<子目录>/<文件名>；子目录名不写死，从路径里取。
function mediaUrl(absPath, fallbackDir) {
  if (!absPath) return ''
  const parts = String(absPath).split(/[\\/]/)
  const file = parts[parts.length - 1]
  const dir = parts.length >= 2 ? parts[parts.length - 2] : fallbackDir
  const ch = String(chapter.value).padStart(3, '0')
  return '/media/' + encodeURIComponent(name.value) + '/chapter_' + ch + '/' + dir + '/' + file
}

function sizeText(bytes) {
  const n = Number(bytes || 0)
  if (!n) return '-'
  if (n > 1024 * 1024) return Math.round(n / 1024 / 1024) + ' MB'
  return Math.round(n / 1024) + ' KB'
}

onMounted(async () => {
  await loadProjects()
  await loadAssets()
})
</script>

<template>
  <section id="view-assets">
    <div class="panel">
      <h2>素材资产</h2>
      <div class="row">
        <div style="flex: 0 0 200px">
          <label>项目</label>
          <select v-model="name" @change="onProjectChange">
            <option v-for="p in projects" :key="projectName(p)" :value="projectName(p)">{{ projectName(p) }}</option>
          </select>
        </div>
        <div style="flex: 0 0 120px">
          <label>集</label>
          <select v-model.number="chapter" @change="loadAssets">
            <option v-for="c in chapters" :key="c.chapter" :value="c.chapter">第 {{ c.chapter }} 集</option>
          </select>
        </div>
        <div style="display: flex; align-items: flex-end; gap: 8px">
          <button class="ghost" @click="loadAssets">刷新</button>
          <button class="ghost" title="把 manual/_inbox 里的文件自动分类归档" @click="organizeManual">整理人工素材</button>
          <button title="整理成标准化素材包，可交给剪辑团队" @click="exportPack">导出素材包</button>
          <label style="display: flex; align-items: center; gap: 6px; font-size: 13px">
            <input v-model="onlyProblem" type="checkbox"> 只看缺失
          </label>
        </div>
      </div>
      <p class="muted">{{ meta }}</p>
      <p v-if="msg" class="muted" style="color: var(--blue)">{{ msg }}</p>
    </div>

    <div v-if="selectedList.length" class="panel">
      <div class="row">
        <div style="flex: 1">
          <b>已选 {{ selectedList.length }} 个镜头</b>
          <span class="muted" style="font-size: 12px">
            {{ selectedList.slice(0, 15).join(', ') }}{{ selectedList.length > 15 ? ' … 等 ' + selectedList.length + ' 个' : '' }}
          </span>
        </div>
        <div style="display: flex; align-items: flex-end; gap: 8px">
          <select v-model="batchOp" style="width: 180px">
            <option value="redo">重做（清状态）</option>
            <option value="choose">统一选用版本</option>
            <option value="priority">标记高优先级</option>
            <option value="delete">删除产物</option>
          </select>
          <input v-model="batchVersion" placeholder="版本如 v001" style="width: 110px">
          <button class="ghost" @click="previewBatchOp">预览</button>
          <button style="background: #e5484d; color: #fff" :disabled="batchBusy" @click="execBatchOp">执行</button>
          <button class="ghost" @click="selected = new Set()">清空选择</button>
        </div>
      </div>
      <div v-if="batchPreview" class="muted" style="margin-top: 10px; font-size: 12px">
        {{ batchPreview.op_desc }} · 影响 {{ batchPreview.count }} 个镜头
        <template v-if="batchPreview.total_size_mb"> · 将释放 {{ batchPreview.total_size_mb }} MB</template>
        <div v-for="it in batchPreview.items.slice(0, 8)" :key="it.index" style="margin-top: 4px">
          #{{ it.index }}（{{ it.shot_id }}）→ {{ it.action }}
        </div>
      </div>
    </div>

    <div class="panel">
      <div class="scroll-box" style="max-height: 600px; overflow: auto">
        <table class="tbl">
          <thead>
            <tr>
              <th style="width: 34px"><input type="checkbox" :checked="allChecked" @change="toggleAll($event.target.checked)"></th>
              <th>镜</th><th>类型</th><th>人物</th><th>场景</th>
              <th>静帧</th><th>视频</th><th>音频</th><th>变体</th>
              <th>状态</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="x in filtered" :key="x.index">
              <td><input type="checkbox" :checked="selected.has(x.index)" @change="toggleShot(x.index, $event.target.checked)"></td>
              <td><b>{{ x.index }}</b></td>
              <td class="muted" style="font-size: 11px">{{ x.shot_type || '' }}</td>
              <td style="font-size: 11px">{{ (x.characters || []).join('、') }}</td>
              <td class="muted" style="font-size: 11px">{{ x.scene || '' }}</td>
              <td>{{ x.files.still ? '✅' : '—' }}</td>
              <td>{{ x.files.video ? '✅' : '—' }}</td>
              <td>{{ (x.files.audio || []).length ? (x.files.audio || []).length + ' 条' : '—' }}</td>
              <td>{{ (x.files.still && x.files.still.variants) || '—' }}</td>
              <td :style="{ color: x.status === 'missing' ? '#e5484d' : (x.status === 'partial' ? '#f5a623' : '#2f9e44'), fontSize: '11px' }">
                {{ x.status }}
              </td>
              <td><button class="ghost" style="padding: 2px 8px; font-size: 12px" @click="openDetail(x.index)">详情</button></td>
            </tr>
            <tr v-if="!filtered.length"><td colspan="11" class="muted">没有素材</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 单镜详情 -->
    <div v-if="detail" class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">镜头 #{{ detail.index }} 详情</h2>
        <button class="ghost" style="margin-left: auto" @click="detail = null">关闭</button>
      </div>
      <p v-if="detailErr" class="muted">{{ detailErr }}</p>
      <div v-if="detail.loading" class="muted">加载中…</div>
      <template v-else-if="detail.shot">
        <p class="muted" style="font-size: 12px">
          {{ detail.shot.shot_type || '' }} · {{ (detail.shot.characters || []).join('、') }} · {{ detail.shot.scene || '' }}
        </p>
        <p style="font-size: 13px">{{ detail.shot.act || detail.shot.narration || '' }}</p>
        <div style="display: flex; gap: 16px; flex-wrap: wrap; align-items: flex-start">
          <div v-if="detail.shot.files && detail.shot.files.still">
            <div class="muted" style="font-size: 12px">静帧（{{ sizeText(detail.shot.files.still.size) }}）</div>
            <img :src="mediaUrl(detail.shot.files.still.path, 'images')"
                 style="max-width: 240px; border-radius: 8px" alt="still">
          </div>
          <div v-if="detail.shot.files && detail.shot.files.video">
            <div class="muted" style="font-size: 12px">视频（{{ sizeText(detail.shot.files.video.size) }}）</div>
            <video :src="mediaUrl(detail.shot.files.video.path, 'videos')"
                   controls style="max-width: 240px; border-radius: 8px"></video>
          </div>
        </div>
      </template>
    </div>
  </section>
</template>
