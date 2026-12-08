<script setup>
import { useRoute, useRouter } from 'vue-router'
import { computed } from 'vue'

const route = useRoute()
const router = useRouter()

// 顶部导航：已迁的 5 个页面；其余（设置/3D/记忆库）留待后续渐进迁移
const tabs = [
  { path: '/', label: '总览' },
  { path: '/assets', label: '素材' },
  { path: '/audit', label: '审核' },
  { path: '/chapter', label: '章节' },
  { path: '/logs', label: '日志' },
  { path: '/memory', label: '记忆库' },
  { path: '/settings', label: '设置' },
]

const active = computed({
  get: () => route.path,
  set: (v) => router.push(v),
})
</script>

<template>
  <div>
    <header class="app-header">
      <h1>🎬 漫剧工厂 <span class="version">v2 · Vue</span></h1>
      <nav class="app-nav">
        <el-menu :default-active="active" mode="horizontal" @select="active = $event">
          <el-menu-item v-for="t in tabs" :key="t.path" :index="t.path">{{ t.label }}</el-menu-item>
        </el-menu>
      </nav>
      <el-tag effect="dark" type="success" size="small">迁移中 8/18</el-tag>
    </header>
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>
