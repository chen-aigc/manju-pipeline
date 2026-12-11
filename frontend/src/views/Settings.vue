<script setup>
// 设置页：供应商下拉 + 预算/开关。
// 数据来自 /api/settings（键值）+ /api/health（各环节可用实现列表）。
// 为什么下拉而不是输入框：值是已注册插件的 id，手打错一个字母要到跑任务才炸。

import { ref, onMounted, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { ENUM_OPTIONS, providerLabel } from '../labels'

const values = ref({})
const health = ref(null)
const loading = ref(false)
const saving = ref(false)
const err = ref('')

// 供应商字段：key → 中文名 + 对应 health.providers 里的类别。
// 为什么做成下拉：这些值只能是「已注册的插件名」，手打容易打错、打错要到跑任务才炸。
const PROVIDER_FIELDS = {
  SCRIPT_PROVIDER: { label: '剧本生成', kind: 'script', hint: '写分镜脚本用哪个模型' },
  IMAGE_PROVIDER: { label: '出图', kind: 'image', hint: '生成分镜图用哪个实现' },
  VIDEO_PROVIDER: { label: '出视频', kind: 'video', hint: '图生视频用哪个实现' },
  TTS_PROVIDER: { label: '配音', kind: 'tts', hint: '文字转语音用哪个实现' },
  BGM_PROVIDER: { label: '配乐', kind: 'bgm', hint: '背景音乐怎么来（不生成也可以）' },
  EDIT_PROVIDER: { label: '剪辑', kind: 'edit', hint: '合成成片用哪个剪辑实现' },
  LOG_PROVIDER: { label: '日志落盘', kind: 'log', hint: '运行日志写成什么格式' },
  SCENE3D_PROVIDER: { label: '3D 场景', kind: 'scene3d', hint: '3D 镜头用哪个实现（没装 Blender 可选 placeholder）' },
}

// 非供应商字段的中文名与说明（很多人不认识这些键名）
const FIELD_LABELS = {
  OUTPUT_RESOLUTION: ['输出分辨率', '成片分辨率，1080p 最常用'],
  OUTPUT_UPSCALE_SHARPEN: ['放大锐化强度', '2K/4K 放大时的锐化系数，1.0~2.0 之间'],
  IMAGE_GEN_SIZE: ['出图尺寸档位', 'draft=草稿（便宜快）/ final=精修'],
  VIDEO_BUDGET_MAX: ['单集视频预算上限（元）', '超过就不再做新视频，防止一次跑飞'],
  COST_ALERT: ['成本告警阈值（元）', '累计到这数就发告警'],
  SCRIPT_BUDGET: ['单集剧本预算（元）', ''],
  IMAGE_BUDGET: ['单集出图预算（元）', ''],
  TTS_BUDGET: ['单集配音预算（元）', ''],
  MEMORY_MAX_CHARS: ['记忆库注入上限（字）', '拼进提示词的记忆最多多少字，防超长'],
  STRICT_MODE: ['严格模式', '开：任一阶段报错就整集失败；关：记录后继续（推荐关）'],
  AUTO_FALLBACK: ['自动降级', '开：某个实现失败时自动换备用实现'],
  EDIT_EXPORT_PACK: ['剪辑后自动打素材包', ''],
  PROJECT_DISK_MAX_MB: ['项目磁盘上限（MB）', '超过会提示清理或归档'],
  IMAGE_STYLE_SUFFIX: ['画风后缀', '拼到每条出图提示词末尾，保证整集风格统一'],
  GRADE_STRENGTH: ['调色强度', '0=不调色，1=默认'],
  DOUBAO_IMAGE_MODEL: ['豆包出图模型', ''],
  DOUBAO_IMAGE_SIZE: ['豆包出图尺寸', '竖屏 1080x1920'],
  JIMENG_MODEL: ['即梦视频模型', ''],
  JIMENG_RESOLUTION: ['即梦分辨率', '720p / 1080p'],
  JIMENG_DURATION: ['即梦单段时长（秒）', ''],
  IMAGE_MODEL: ['本地出图底模', 'sd15 / sdxl'],
  SDXL_HIRES: ['SDXL 高清修复', '慢一倍，质量更好'],
  COMFY_LORA: ['角色 LoRA 文件名', '留空=不用 LoRA；填 loras 目录下的文件名'],
  COMFY_LORA_STRENGTH: ['LoRA 权重', '0.6~0.9 之间，太高会崩脸'],
  VOLC_TTS_VOICE: ['火山配音音色', ''],
}

const providerRows = computed(() =>
  Object.entries(PROVIDER_FIELDS)
    .filter(([k]) => k in values.value)
    .map(([k, meta]) => ({
      key: k,
      ...meta,
      options: (health.value?.providers?.[meta.kind]) || [],
    })),
)

// 供应商字段单独一张表（key → 中文名 + health 里的实现列表），
// 其余参数按 key 排序展示：后端 config 是动态的，新增键不用改前端也能列出来。
const otherRows = computed(() => {
  const known = new Set(Object.keys(PROVIDER_FIELDS))
  return Object.keys(values.value)
    .filter((k) => !known.has(k))
    .sort()
    .map((k) => {
      const meta = FIELD_LABELS[k] || []
      return {
        key: k,
        label: meta[0] || k,
        desc: meta[1] || '',
        type: typeof values.value[k],
        value: values.value[k],
        // 枚举型参数用下拉（值→中文），其余按类型渲染
        options: ENUM_OPTIONS[k] || null,
      }
    })
})

async function load() {
  loading.value = true
  err.value = ''
  try {
    const [h, s] = await Promise.all([api.health(), api.settings()])
    health.value = h
    values.value = (s && s.values) || {}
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
        <span class="muted">改完保存，下次跑任务生效；供应商只能从「已注册的实现」里选</span>
      </div>
    </div>

    <div class="card">
      <h3 class="section-title">各环节用什么（最常改的就是这里）</h3>
      <el-form label-width="200px" style="max-width: 860px">
        <el-form-item v-for="r in providerRows" :key="r.key" :label="r.label">
          <el-select v-model="values[r.key]" style="width: 300px">
            <el-option v-for="o in r.options" :key="o" :label="providerLabel(o) + '（' + o + '）'" :value="o" />
          </el-select>
          <span class="muted" style="margin-left: 12px">{{ r.hint }}</span>
        </el-form-item>
      </el-form>
    </div>

    <div class="card">
      <h3 class="section-title">其他参数</h3>
      <el-form label-width="220px" style="max-width: 900px">
        <el-form-item v-for="r in otherRows" :key="r.key">
          <template #label>
            <span>{{ r.label }}</span>
          </template>
          <el-switch v-if="r.type === 'boolean'" v-model="values[r.key]" />
          <el-select v-else-if="r.options" v-model="values[r.key]" style="width: 300px">
            <el-option v-for="o in r.options" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <el-input-number v-else-if="r.type === 'number'" v-model="values[r.key]" :step="r.key.includes('BUDGET') || r.key.includes('ALERT') ? 1 : 0.1" style="width: 200px" />
          <el-input v-else v-model="values[r.key]" style="width: 100%; max-width: 520px" />
          <div class="muted" style="font-size: 12px; margin-top: 4px">
            {{ r.desc }}<template v-if="r.desc"> · </template>参数名 {{ r.key }}
          </div>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>
