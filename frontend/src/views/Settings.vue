<script setup>
import { ref, onMounted, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const values = ref({})
const loading = ref(false)
const saving = ref(false)
const err = ref('')

// 只展示最常改的一组（供应商 / 预算 / 开关），其余键留在「全部参数」里可滚
const KEY_GROUPS = [
  {
    title: '环节供应商',
    keys: ['SCRIPT_PROVIDER', 'IMAGE_PROVIDER', 'VIDEO_PROVIDER', 'TTS_PROVIDER', 'BGM_PROVIDER', 'EDIT_PROVIDER'],
  },
  {
    title: '预算与成本告警',
    keys: ['SCRIPT_BUDGET', 'IMAGE_BUDGET', 'TTS_BUDGET', 'VIDEO_BUDGET_MAX', 'COST_ALERT'],
  },
  {
    title: '输出与风格',
    keys: ['OUTPUT_RESOLUTION', 'IMAGE_GEN_SIZE', 'IMAGE_STYLE_SUFFIX'],
  },
  {
    title: '行为开关',
    keys: ['STRICT_MODE', 'AUTO_FALLBACK', 'EDIT_EXPORT_PACK', 'MEMORY_MAX_CHARS'],
  },
]

const otherKeys = computed(() => {
  const known = new Set(KEY_GROUPS.flatMap((g) => g.keys))
  return Object.keys(values.value).filter((k) => !known.has(k)).sort()
})

const groups = computed(() =>
  KEY_GROUPS.map((g) => ({
    title: g.title,
    items: g.keys.filter((k) => k in values.value).map((k) => ({ key: k, value: values.value[k] })),
  })).filter((g) => g.items.length),
)

async function load() {
  loading.value = true
  err.value = ''
  try {
    const d = await api.settings()
    values.value = (d && d.values) || {}
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    await api.saveSettings(values.value)
    ElMessage.success('已保存（下次任务生效）')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">设置</h3>
      <div class="toolbar">
        <el-button type="primary" :loading="loading" @click="load">重新读取</el-button>
        <el-button type="success" :loading="saving" @click="save">保存</el-button>
        <span class="muted">对应 POST /api/settings；改供应商是「换模型」最常用的操作</span>
      </div>
      <p v-if="!generated" class="muted">参数来自后端 config，保存后写回并影响后续任务。</p>
    </div>

    <div v-for="g in groups" :key="g.title" class="card">
      <h3 class="section-title">{{ g.title }}</h3>
      <el-form label-width="200px" style="max-width: 760px">
        <el-form-item v-for="it in g.items" :key="it.key" :label="it.key">
          <el-switch v-if="typeof it.value === 'boolean'" v-model="values[it.key]" />
          <el-input v-else-if="typeof it.value === 'number'" v-model.number="values[it.key]" style="width: 220px" />
          <el-input v-else v-model="values[it.key]" style="width: 100%" />
        </el-form-item>
      </el-form>
    </div>

    <div v-if="otherKeys.length" class="card">
      <h3 class="section-title">其他参数（{{ otherKeys.length }}）</h3>
      <el-form label-width="220px" style="max-width: 820px">
        <el-form-item v-for="k in otherKeys" :key="k" :label="k">
          <el-switch v-if="typeof values[k] === 'boolean'" v-model="values[k]" />
          <el-input v-else-if="typeof values[k] === 'number'" v-model.number="values[k]" style="width: 220px" />
          <el-input v-else v-model="values[k]" />
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>
