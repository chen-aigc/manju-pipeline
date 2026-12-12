<script setup>
// 设置（从 legacy 迁移）：供应商从「已注册实现」下拉选，其余参数按类型渲染。
// 为什么下拉：值是插件 id，手打错一个字母要到跑任务才炸。
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'

const values = ref({})
const providers = ref({})
const msg = ref('')
const saving = ref(false)

// 环节 → 中文名（顺序即页面顺序）
const PROVIDER_FIELDS = [
  ['SCRIPT_PROVIDER', '写剧本', 'script'],
  ['IMAGE_PROVIDER', '画图', 'image'],
  ['VIDEO_PROVIDER', '做视频', 'video'],
  ['TTS_PROVIDER', '配音', 'tts'],
  ['BGM_PROVIDER', '背景音乐', 'bgm'],
  ['EDIT_PROVIDER', '剪辑', 'edit'],
  ['LOG_PROVIDER', '日志落盘', 'log'],
]

// 关键数值项给中文名；其余键直接显示原名（后端 config 是动态的）
const LABELS = {
  SCRIPT_BUDGET: '单集剧本预算（元）',
  IMAGE_BUDGET: '单集出图预算（元）',
  TTS_BUDGET: '单集配音预算（元）',
  VIDEO_BUDGET_MAX: '单集视频预算上限（元）',
  COST_ALERT: '成本告警阈值（元）',
  OUTPUT_RESOLUTION: '输出分辨率',
  IMAGE_GEN_SIZE: '出图档位',
  IMAGE_STYLE_SUFFIX: '画风后缀',
  STRICT_MODE: '严格模式（任一环节失败即整集失败）',
  AUTO_FALLBACK: '自动降级（失败时换备用实现）',
  EDIT_EXPORT_PACK: '剪辑后自动打素材包',
  MEMORY_MAX_CHARS: '记忆库注入上限（字）',
  COMFY_LORA: '角色 LoRA 文件名',
  COMFY_LORA_STRENGTH: 'LoRA 权重',
}

const providerRows = computed(() =>
  PROVIDER_FIELDS.filter(([k]) => k in values.value).map(([k, label, kind]) => ({
    key: k,
    label,
    options: providers.value[kind] || [],
  })),
)

const otherKeys = computed(() => {
  const known = new Set(PROVIDER_FIELDS.map(([k]) => k))
  return Object.keys(values.value).filter((k) => !known.has(k)).sort()
})

async function load() {
  msg.value = ''
  try {
    const s = await api.settings()
    values.value = s.values || {}
    providers.value = s.providers || {}
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

async function save() {
  saving.value = true
  try {
    await api.saveSettings(values.value)
    msg.value = '已保存（下次任务生效）'
  } catch (e) {
    msg.value = '保存失败：' + e.message
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <section id="view-settings">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">设置</h2>
        <button class="ghost" style="margin-left: auto" @click="load">重新读取</button>
        <button style="margin-left: 8px" :disabled="saving" @click="save">保存</button>
      </div>
      <p class="muted">{{ msg || '改完保存，下次任务生效；供应商只能从「已注册的实现」里选。' }}</p>
    </div>

    <div class="panel">
      <h2>各环节用什么</h2>
      <div class="row" style="flex-direction: column; align-items: stretch; gap: 8px">
        <div v-for="r in providerRows" :key="r.key" style="display: flex; align-items: center; gap: 10px">
          <span style="flex: 0 0 90px; font-size: 13px">{{ r.label }}</span>
          <select v-model="values[r.key]" style="max-width: 260px">
            <option v-for="o in r.options" :key="o" :value="o">{{ o }}</option>
          </select>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>其他参数</h2>
      <div style="max-width: 780px">
        <div v-for="k in otherKeys" :key="k" style="margin-bottom: 10px">
          <label style="display: block; font-size: 12px; margin-bottom: 4px">
            {{ LABELS[k] || k }}
            <span class="muted" style="font-size: 11px">（{{ k }}）</span>
          </label>
          <input v-if="typeof values[k] === 'boolean'" type="checkbox" v-model="values[k]">
          <input v-else-if="typeof values[k] === 'number'" type="number" step="any" v-model.number="values[k]" style="width: 200px">
          <input v-else v-model="values[k]" style="width: 100%; max-width: 520px">
        </div>
      </div>
    </div>
  </section>
</template>
