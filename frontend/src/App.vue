<script setup>
// 应用外壳：顶部导航 + 路由出口。
// 导航顺序按使用频率排：生产（总览/素材/审核/报告）→ 分析（章节/日志/审计/版本/
// 记忆库/账单）→ 运维（队列/巡检/设置/系统/插件/回收站/3D）。

import { useRoute, useRouter } from 'vue-router'
import { computed, onMounted } from 'vue'
import { installNetworkWatchers } from './resilience'

const route = useRoute()
const router = useRouter()

// 401 登出 / 断网恢复提示：挂一次，全站生效
onMounted(() => installNetworkWatchers(router))

// 顶部导航：18 页全部迁完，这里按使用频率排序（生产 → 审核 → 配置 → 运维）
const tabs = [
  { path: '/', label: '总览' },
  { path: '/assets', label: '素材' },
  { path: '/audit', label: '审核' },
  { path: '/report', label: '报告' },
  { path: '/chapter', label: '章节' },
  { path: '/logs', label: '日志' },
  { path: '/audit-report', label: '审计' },
  { path: '/versions', label: '版本' },
  { path: '/memory', label: '记忆库' },
  { path: '/spend', label: '账单' },
  { path: '/queue', label: '队列' },
  { path: '/statecheck', label: '巡检' },
  { path: '/settings', label: '设置' },
  { path: '/system', label: '系统' },
  { path: '/plugins', label: '插件' },
  { path: '/trash', label: '回收站' },
  { path: '/radio', label: '电台' },
  { path: '/3d', label: '3D' },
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
      <el-tag effect="dark" type="success" size="small">Vue 版 18/18</el-tag>
    </header>
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>
