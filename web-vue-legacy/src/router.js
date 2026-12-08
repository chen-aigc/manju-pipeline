import { createRouter, createWebHashHistory } from 'vue-router'
import Home from './views/Home.vue'
import Job from './views/Job.vue'
import Chapter from './views/Chapter.vue'
import Memory from './views/Memory.vue'
import Logs from './views/Logs.vue'
import Users from './views/Users.vue'
import Usage from './views/Usage.vue'
import Resources from './views/Resources.vue'
import Snapshots from './views/Snapshots.vue'
import Versions from './views/Versions.vue'
import Assets from './views/Assets.vue'
import Trash from './views/Trash.vue'
import Ext3D from './views/Ext3D.vue'
import Radio from './views/Radio.vue'
import Settings from './views/Settings.vue'
import Monitor from './views/Monitor.vue'
import Story from './views/Story.vue'
import Audit from './views/Audit.vue'

// 路由顺序 = legacy 导航顺序（用户已经习惯这个顺序，不重新排）
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Home, meta: { view: 'home', title: '首页' } },
    { path: '/job', component: Job, meta: { view: 'job', title: '进度' } },
    { path: '/chapter', component: Chapter, meta: { view: 'chapter', title: '成片' } },
    { path: '/memory', component: Memory, meta: { view: 'memory', title: '记忆' } },
    { path: '/logs', component: Logs, meta: { view: 'logs', title: '日志' } },
    { path: '/monitor', component: Monitor, meta: { view: 'monitor', title: '实时监控' } },
    { path: '/usage', component: Usage, meta: { view: 'usage', title: '用量' } },
    { path: '/ext3d', component: Ext3D, meta: { view: 'ext3d', title: '3D 场景' } },
    { path: '/radio', component: Radio, meta: { view: 'radio', title: '电台' } },
    { path: '/assets', component: Assets, meta: { view: 'assets', title: '素材' } },
    { path: '/versions', component: Versions, meta: { view: 'versions', title: '版本' } },
    { path: '/snapshots', component: Snapshots, meta: { view: 'snapshots', title: '快照' } },
    { path: '/resources', component: Resources, meta: { view: 'resources', title: '资源' } },
    { path: '/trash', component: Trash, meta: { view: 'trash', title: '回收站' } },
    { path: '/story', component: Story, meta: { view: 'story', title: '剧情状态' } },
    { path: '/audit', component: Audit, meta: { view: 'audit', title: '质量审核' } },
    { path: '/settings', component: Settings, meta: { view: 'settings', title: '设置' } },
    { path: '/users', component: Users, meta: { view: 'users', title: '用户' } },
  ],
})

export default router
