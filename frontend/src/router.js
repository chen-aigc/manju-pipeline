import { createRouter, createWebHashHistory } from 'vue-router'
import Home from './views/Home.vue'
import Assets from './views/Assets.vue'
import Audit from './views/Audit.vue'
import Chapter from './views/Chapter.vue'
import Logs from './views/Logs.vue'

// 用 hash 路由：挂到 FastAPI 静态目录下 /vue/index.html#/assets 也能直接刷新，
// 不需要服务端补 rewrite（和原生版一样，部署零配置）。
export default createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'home', component: Home, meta: { title: '总览' } },
    { path: '/assets', name: 'assets', component: Assets, meta: { title: '素材' } },
    { path: '/audit', name: 'audit', component: Audit, meta: { title: '审核' } },
    { path: '/chapter', name: 'chapter', component: Chapter, meta: { title: '章节' } },
    { path: '/logs', name: 'logs', component: Logs, meta: { title: '日志' } },
  ],
})
