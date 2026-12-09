import { createRouter, createWebHashHistory } from 'vue-router'
import Home from './views/Home.vue'
import Assets from './views/Assets.vue'
import Audit from './views/Audit.vue'
import Chapter from './views/Chapter.vue'
import Logs from './views/Logs.vue'
import Memory from './views/Memory.vue'
import Settings from './views/Settings.vue'
import Queue from './views/Queue.vue'
import Versions from './views/Versions.vue'
import Spend from './views/Spend.vue'
import AuditReport from './views/AuditReport.vue'
import Radio from './views/Radio.vue'
import System from './views/System.vue'
import Plugins from './views/Plugins.vue'
import Trash from './views/Trash.vue'
import Scenes3D from './views/Scenes3D.vue'
import StateCheck from './views/StateCheck.vue'
import Report from './views/Report.vue'
import Login from './views/Login.vue'

// 用 hash 路由：挂到 FastAPI 静态目录下 /vue/index.html#/assets 也能直接刷新，
// 不需要服务端补 rewrite（和原生版一样，部署零配置）。
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', name: 'login', component: Login, meta: { title: '登录', public: true } },
    { path: '/', name: 'home', component: Home, meta: { title: '总览' } },
    { path: '/assets', name: 'assets', component: Assets, meta: { title: '素材' } },
    { path: '/audit', name: 'audit', component: Audit, meta: { title: '审核' } },
    { path: '/chapter', name: 'chapter', component: Chapter, meta: { title: '章节' } },
    { path: '/logs', name: 'logs', component: Logs, meta: { title: '日志' } },
    { path: '/memory', name: 'memory', component: Memory, meta: { title: '记忆库' } },
    { path: '/settings', name: 'settings', component: Settings, meta: { title: '设置' } },
    { path: '/queue', name: 'queue', component: Queue, meta: { title: '队列' } },
    { path: '/versions', name: 'versions', component: Versions, meta: { title: '版本' } },
    { path: '/spend', name: 'spend', component: Spend, meta: { title: '账单' } },
    { path: '/audit-report', name: 'audit-report', component: AuditReport, meta: { title: '审计' } },
    { path: '/radio', name: 'radio', component: Radio, meta: { title: '电台' } },
    { path: '/report', name: 'report', component: Report, meta: { title: '报告' } },
    { path: '/system', name: 'system', component: System, meta: { title: '系统' } },
    { path: '/plugins', name: 'plugins', component: Plugins, meta: { title: '插件' } },
    { path: '/statecheck', name: 'statecheck', component: StateCheck, meta: { title: '巡检' } },
    { path: '/trash', name: 'trash', component: Trash, meta: { title: '回收站' } },
    { path: '/3d', name: '3d', component: Scenes3D, meta: { title: '3D' } },
  ],
})

// 守卫只在「后端开了鉴权」时才拦：状态在 App 启动时拉一次缓存到 localStorage，
// 避免每次跳转都请求 /api/auth/status。
// 守卫只在后端真的开了鉴权时才拦：状态缓存在 localStorage（App 启动时刷一次），
// 否则每次跳转都要多打一次 /api/auth/status，单机自用没必要。
router.beforeEach((to) => {
  const enabled = localStorage.getItem('manju_auth_enabled') === '1'
  const token = localStorage.getItem('manju_token') || ''
  if (enabled && !token && !to.meta.public) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  return true
})

export default router
