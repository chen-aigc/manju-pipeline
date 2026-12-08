<script setup>
import { useRoute, useRouter } from 'vue-router'
import { computed } from 'vue'

const route = useRoute()
const router = useRouter()

// 顶部导航：和原生版一致的三入口（总览 / 素材 / 审核），
// 其余页面（章节、3D、设置）留待后续渐进迁移。
const tabs = [
  { path: '/', label: '总览' },
  { path: '/assets', label: '素材' },
  { path: '/audit', label: '审核' },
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
      <el-tag effect="dark" type="success" size="small">迁移中</el-tag>
    </header>
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>
