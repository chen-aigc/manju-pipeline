<script setup>
// 3D 场景（从 legacy 迁移）：场景列表 + 渲染（预览/正式）。
// 默认关闭：2D 水墨风不需要 3D，Blender 路径没配好时会明确提示。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const data = ref(null)
const msg = ref('')
const busy = ref(false)
const outUrl = ref('')

async function load() {
  msg.value = ''
  try {
    data.value = await api.scenes3d()
  } catch (e) {
    msg.value = '读取失败：' + e.message
  }
}

async function renderScenes(preview) {
  if (!data.value || !data.value.available) {
    msg.value = 'Blender 不可用，先配 BLENDER_EXE'
    return
  }
  busy.value = true
  try {
    const r = await api.render3d({ preview: !!preview })
    outUrl.value = r.output_url || r.url || ''
    msg.value = '渲染完成：' + (r.output || outUrl.value || '')
  } catch (e) {
    msg.value = '渲染失败：' + e.message
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <section id="view-ext3d">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">3D 场景</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
        <button class="ghost" style="margin-left: 8px" :disabled="busy" @click="renderScenes(true)">预览</button>
        <button class="ghost" style="margin-left: 8px" :disabled="busy" @click="renderScenes(false)">正式渲染</button>
      </div>
      <p class="muted">{{ msg || (data && data.note) || '2D 内容不需要 3D；要做 3D 剧目时才需要 Blender。' }}</p>
      <p v-if="data && !data.available" class="muted" style="color: #f5a623">
        当前不可用：{{ data.note || 'Blender 未配置' }}
      </p>
      <table v-if="data && data.scenes && data.scenes.length" class="tbl">
        <thead><tr><th>场景</th><th>文件</th></tr></thead>
        <tbody>
          <tr v-for="s in data.scenes" :key="s.name">
            <td>{{ s.name }}</td>
            <td class="muted" style="font-size: 11px">{{ s.path }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">没有场景文件</p>
      <video v-if="outUrl" :src="outUrl" controls style="max-width: 480px; margin-top: 12px; border-radius: 8px"></video>
    </div>
  </section>
</template>
