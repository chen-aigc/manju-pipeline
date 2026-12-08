<script setup>
// 剧情状态（从 legacy 迁移）：story_state.json 的逐镜角色/场景/情绪 + 剧情摘要 + 规则。
// 用途：查「这个角色这场戏为什么穿这件衣服」，以及给下一集继承设定。
import { ref, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const chapters = ref([])
const chapter = ref(1)
const data = ref(null)
const msg = ref('')
const onlyEmpty = ref(false)

const projectName = (p) => (typeof p === 'string' ? p : p.name || '')
const shotRows = () => {
  const shots = (data.value && data.value.shots) || {}
  const rows = Object.entries(shots).map(([k, v]) => ({ shot: k, ...(v || {}) }))
  return onlyEmpty.value ? rows.filter((r) => !r.characters || !Object.keys(r.characters).length) : rows
}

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

async function load() {
  if (!name.value) return
  msg.value = ''
  try {
    data.value = await api.story(name.value, chapter.value)
  } catch (e) {
    msg.value = '读取失败：' + e.message
    data.value = null
  }
}

function onProjectChange() {
  syncChapters()
  load()
}

onMounted(async () => {
  await loadProjects()
  await load()
})
</script>

<template>
  <section id="view-story">
    <div class="panel">
      <div style="display: flex; align-items: center; margin-bottom: 10px">
        <h2 style="margin: 0">剧情状态</h2>
        <button class="ghost" style="margin-left: auto" @click="load">刷新</button>
      </div>
      <div class="row">
        <div style="flex: 0 0 200px">
          <label>项目</label>
          <select v-model="name" @change="onProjectChange">
            <option v-for="p in projects" :key="projectName(p)" :value="projectName(p)">{{ projectName(p) }}</option>
          </select>
        </div>
        <div style="flex: 0 0 120px">
          <label>集</label>
          <select v-model.number="chapter" @change="load">
            <option v-for="c in chapters" :key="c.chapter" :value="c.chapter">第 {{ c.chapter }} 集</option>
          </select>
        </div>
        <div style="display: flex; align-items: flex-end; gap: 8px">
          <label style="display: flex; align-items: center; gap: 6px; font-size: 13px; white-space: nowrap">
            <input v-model="onlyEmpty" type="checkbox"> 只看没记录角色/场景的镜
          </label>
        </div>
      </div>
      <p class="muted">{{ msg || 'story_state 记录每镜的角色情绪、服装、场景；跑下一集时可继承。' }}</p>
      <p v-if="data && data.summary" style="font-size: 13px; line-height: 1.8">{{ data.summary }}</p>
      <p v-if="data && !data.exists" class="muted">这一集还没有剧情状态文件（跑过剧本后生成）</p>
    </div>

    <div class="panel">
      <h2>逐镜状态（{{ shotRows().length }}）</h2>
      <div class="scroll-box" style="max-height: 620px; overflow: auto">
        <table class="tbl">
          <thead><tr><th>镜</th><th>场景</th><th>角色 / 情绪 / 服装</th></tr></thead>
          <tbody>
            <tr v-for="r in shotRows()" :key="r.shot">
              <td>{{ r.shot }}</td>
              <td>{{ r.scene || '-' }}</td>
              <td class="muted" style="font-size: 12px">
                <template v-if="r.characters && Object.keys(r.characters).length">
                  <span v-for="(v, k) in r.characters" :key="k">
                    {{ k }}：{{ (v && v.emotion) || '—' }} / {{ (v && v.clothing) || '—' }}；
                  </span>
                </template>
                <span v-else>—</span>
              </td>
            </tr>
            <tr v-if="!shotRows().length"><td colspan="3" class="muted">暂无数据</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
