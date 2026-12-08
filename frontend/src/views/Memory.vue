<script setup>
// 记忆库页：角色（外貌/seed/处境）、道具、地点三张表。
// 数据来自 /api/memory/{name}。
// 为什么重要：改这里等于改「这个角色在整部片子里长什么样」，跨镜一致性靠它。

import { ref, onMounted } from 'vue'
import { api } from '../api'

const projects = ref([])
const name = ref('')
const memory = ref(null)
const loading = ref(false)
const err = ref('')

async function loadProjects() {
  try {
    const p = await api.projects()
    projects.value = Array.isArray(p) ? p : (p.projects || [])
    if (!name.value && projects.value.length) name.value = projectName(projects.value[0])
  } catch (e) {
    err.value = e.message
  }
}

async function load() {
  if (!name.value) return
  loading.value = true
  err.value = ''
  try {
    memory.value = await api.memory(name.value)
  } catch (e) {
    err.value = e.message
    memory.value = null
  } finally {
    loading.value = false
  }
}

function projectName(p) {
  return typeof p === 'string' ? p : (p.name || '')
}

// 记忆库是「六大类」结构，这里只挑对选角/选景最有用的四类展示
// 后端 memory 是「名字 → 属性对象」的字典，el-table 要的是数组；
// 这里把 key 拍平成一行，角色名既当标识又当第一列展示。
function rows(obj) {
  return Object.entries(obj || {}).map(([k, v]) => ({ key: k, ...(v || {}) }))
}

const characters = () => rows(memory.value?.characters)
const props = () => rows(memory.value?.props)
const locations = () => rows(memory.value?.world?.locations)

onMounted(async () => {
  await loadProjects()
  await load()
})
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" type="error" show-icon :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">记忆库</h3>
      <div class="toolbar">
        <el-select v-model="name" placeholder="项目" filterable style="width: 200px" @change="load">
          <el-option v-for="p in projects" :key="projectName(p)" :label="projectName(p)" :value="projectName(p)" />
        </el-select>
        <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
        <el-tag v-if="memory && memory.corrupt" type="danger" size="small">记忆文件损坏，已降级为空</el-tag>
      </div>
      <p class="muted">
        角色记忆用来保证跨镜一致性：外貌提示词 + seed + 处境 + 关系；改这里等于改「这个角色在整部片子里长什么样」。
      </p>
    </div>

    <div class="card">
      <h3 class="section-title">角色（{{ characters().length }}）</h3>
      <el-table v-if="characters().length" :data="characters()" size="small">
        <el-table-column prop="key" label="角色" width="110" />
        <el-table-column prop="appearance_en" label="英文外貌要点" show-overflow-tooltip />
        <el-table-column prop="seed" label="seed" width="90" />
        <el-table-column prop="first_seen" label="首现镜" width="90" />
        <el-table-column prop="state" label="当前处境" width="140" show-overflow-tooltip />
      </el-table>
      <el-empty v-else description="还没有角色记忆" :image-size="64" />
    </div>

    <div class="card">
      <h3 class="section-title">道具（{{ props().length }}）</h3>
      <el-table v-if="props().length" :data="props()" size="small">
        <el-table-column prop="key" label="道具" width="120" />
        <el-table-column prop="appearance_en" label="外观要点" show-overflow-tooltip />
        <el-table-column prop="holder" label="持有者" width="120" />
      </el-table>
      <el-empty v-else description="还没有道具记忆" :image-size="64" />
    </div>

    <div class="card">
      <h3 class="section-title">地点（{{ locations().length }}）</h3>
      <el-table v-if="locations().length" :data="locations()" size="small">
        <el-table-column prop="key" label="地点" width="140" />
        <el-table-column prop="desc" label="描述" show-overflow-tooltip />
      </el-table>
      <el-empty v-else description="还没有地点记忆" :image-size="64" />
    </div>
  </div>
</template>
