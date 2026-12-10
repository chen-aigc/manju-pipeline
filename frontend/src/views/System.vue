<script setup>
// 系统页：服务健康 + 显卡（显存/利用率/温度/功耗）+ 各环节可用实现。
// 数据来自 /api/health 和 /api/gpu。
// 为什么单列一页：换供应商前先看这里，知道这台机器现在能跑哪些实现。

import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { providerLabel } from '../labels'

const health = ref(null)
const gpu = ref(null)
const err = ref('')
const loading = ref(false)
// 操作审计：中间件统一记录所有写操作（谁/什么接口/成功没）
const oplog = ref([])
const opSummary = ref(null)
// 审计筛选：按人 / 方法 / 时间窗 / 接口 / 只看失败（都在服务端过滤，最多 100 条）
const opFilter = ref({ user: '', method: '', minutes: 1440, q: '', failed: false })

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [h, g] = await Promise.all([api.health(), api.gpu()])
    health.value = h
    gpu.value = g
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
  await loadOplog()
}

async function loadOplog() {
  const f = opFilter.value
  try {
    const a = await api.auditLog({
      limit: 100,
      user: f.user || undefined,
      method: f.method || undefined,
      minutes: f.minutes || undefined,
      q: f.q || undefined,
      failed: f.failed ? 1 : undefined,
    })
    oplog.value = a.items || []
    opSummary.value = a.summary || null
  } catch (e) {
    // 审计读不到不影响系统页其它信息，静默降级
    oplog.value = []
  }
}

// 时间戳（秒）→ 本地 HH:mm:ss，看「谁刚改了什么」够用
function fmtTime(ts) {
  const d = new Date(Number(ts || 0) * 1000)
  return d.toLocaleTimeString('zh-CN', { hour12: false })
}

// 环节 id → 中文名。后端 health.providers 只给 id（script/image/…），
// 直接显示给人看不懂，所以这里查表翻译；没收录的退回 id 本身。
const KIND_CN = {
  script: '写剧本',
  image: '出图',
  video: '出视频',
  tts: '配音',
  audio: '配音',
  bgm: '配乐',
  edit: '剪辑',
  log: '日志落盘',
  scene3d: '3D 场景',
  radio: '电台',
  embedding: '向量检索',
}

// 环节顺序固定成生产链路的顺序，而不是后端字典的字母序
const KIND_ORDER = ['script', 'image', 'video', 'tts', 'audio', 'bgm', 'edit', 'log', 'scene3d', 'embedding', 'radio']

const providerRows = computed(() => {
  const provs = (health.value && health.value.providers) || {}
  const rows = Object.keys(provs).map((kind) => ({
    kind,
    label: KIND_CN[kind] || kind,
    items: provs[kind] || [],
  }))
  // 电台排最后：用得少，但不是已下线（页面在 #/radio）
  return rows.sort((a, b) => {
    const ia = KIND_ORDER.indexOf(a.kind)
    const ib = KIND_ORDER.indexOf(b.kind)
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib)
  })
})

onMounted(load)
// 维护要点：
// 1. health.providers 是 {环节: [实现 id...]}，只表示「注册了」，不表示「配了 key 能用」；
// 2. GPU 不可用时 available=false，页面要正常降级，别让整页报错；
// 3. 这一页是「换供应商前先看」的地方，所以只读不写。
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">系统状态</h3>
      <div class="toolbar">
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-tag v-if="health" :type="health.ok ? 'success' : 'danger'" size="small">
          {{ health.ok ? '服务正常' : '服务异常' }}
        </el-tag>
      </div>
      <p v-if="health" class="muted">项目目录：{{ health.projects_dir }}</p>
    </div>

    <div class="card">
      <h3 class="section-title">显卡</h3>
      <template v-if="gpu && gpu.available">
        <div v-for="g in gpu.gpus" :key="g.index" class="detail-grid" style="margin-bottom: 14px">
          <div class="detail-item"><span class="muted">型号</span><b>{{ g.name }}</b></div>
          <div class="detail-item"><span class="muted">显存</span><b>{{ g.mem_used_mb }} / {{ g.mem_total_mb }} MB（{{ g.mem_pct }}%）</b></div>
          <div class="detail-item"><span class="muted">利用率</span><b>{{ g.util_pct }}%</b></div>
          <div class="detail-item"><span class="muted">温度</span><b>{{ g.temp_c }} °C</b></div>
          <div class="detail-item"><span class="muted">功耗</span><b>{{ g.power_w }} W</b></div>
        </div>
      </template>
      <el-empty v-else description="没有可用显卡（或未装 nvidia-smi）" :image-size="64" />
    </div>

    <div class="card">
      <h3 class="section-title">
        最近操作
        <span class="muted" style="font-size: 12px; font-weight: 400">
          （写操作审计：谁在什么时候改了什么；今天共 {{ (opSummary && opSummary.total) || 0 }} 次）
        </span>
      </h3>
      <div class="toolbar" style="margin-bottom: 10px">
        <el-input v-model="opFilter.user" placeholder="操作人" clearable style="width: 130px" @change="loadOplog" />
        <el-select v-model="opFilter.method" placeholder="方法" clearable style="width: 110px" @change="loadOplog">
          <el-option label="POST" value="POST" />
          <el-option label="PUT" value="PUT" />
          <el-option label="PATCH" value="PATCH" />
          <el-option label="DELETE" value="DELETE" />
        </el-select>
        <el-select v-model="opFilter.minutes" style="width: 130px" @change="loadOplog">
          <el-option label="最近 1 小时" :value="60" />
          <el-option label="最近 24 小时" :value="1440" />
          <el-option label="最近 7 天" :value="10080" />
          <el-option label="不限时间" :value="0" />
        </el-select>
        <el-input v-model="opFilter.q" placeholder="接口路径，如 settings" clearable style="width: 180px" @change="loadOplog" />
        <el-checkbox v-model="opFilter.failed" label="只看失败" @change="loadOplog" />
        <el-button size="small" @click="loadOplog">查询</el-button>
      </div>
      <el-table v-if="oplog.length" :data="oplog" size="small" max-height="320">
        <el-table-column label="时间" width="100">
          <template #default="{ row }">{{ fmtTime(row.ts) }}</template>
        </el-table-column>
        <el-table-column prop="user" label="操作人" width="120" />
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.method === 'DELETE' ? 'danger' : 'info'">{{ row.method }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="path" label="接口" show-overflow-tooltip />
        <el-table-column label="结果" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status < 400 ? 'success' : 'danger'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="80">
          <template #default="{ row }">{{ row.ms }} ms</template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="没有符合条件的记录（换个筛选条件试试）" :image-size="64" />
    </div>

    <div v-if="health && health.providers" class="card">
      <h3 class="section-title">各环节可用实现</h3>
      <el-descriptions :column="1" border>
        <el-descriptions-item v-for="r in providerRows" :key="r.kind" :label="r.label">
          <span
            v-for="id in r.items"
            :key="id"
            :title="id"
            class="plug-chip"
          >{{ providerLabel(id) }}</span>
          <span v-if="!r.items.length" class="muted">没有可用实现</span>
        </el-descriptions-item>
      </el-descriptions>
      <p class="muted" style="margin-top: 10px">
        这里只表示「插件已注册」，不代表 key 配好了 —— 真要跑，去「设置」页挑一个能用的。
      </p>
    </div>
  </div>
</template>
