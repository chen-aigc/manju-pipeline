<script setup>
import { useRoute, useRouter } from 'vue-router'
import { computed } from 'vue'

const route = useRoute()
const router = useRouter()

// 顶部导航：已迁的页面（12 页）。剩下的 3D / 历史 / 系统 / 插件 / 巡检留待后续。
const tabs = [
  { path: '/', label: '总览' },
  { path: '/assets', label: '素材' },
  { path: '/audit', label: '审核' },
  { path: '/chapter', label: '章节' },
  { path: '/logs', label: '日志' },
  { path: '/memory', label: '记忆库' },
  { path: '/settings', label: '设置' },
  { path: '/queue', label: '队列' },
  { path: '/versions', label: '版本' },
  { path: '/spend', label: '账单' },
  { path: '/audit-report', label: '审计' },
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
      <el-tag effect="dark" type="success" size="small">迁移中 12/18</el-tag>
    </header>
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>
