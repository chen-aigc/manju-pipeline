import axios from 'axios'

// 统一出口：后端是 FastAPI，路径都在 /api 下；
// 鉴权走 localStorage 里的 token（和原生 JS 版保持同一套约定，方便新旧页面共存）。
//
// 前端容灾的三道保险都在这一层（页面不用各写一遍）：
//   1. 超时 20s —— 后端卡死时页面不会永远转圈
//   2. GET 自动重试 2 次（400/800ms 退避）—— 网络抖一下不用手动刷新
//   3. 401 → 广播 manju:unauthorized —— 由 App 统一清 token 并跳登录
const http = axios.create({
  baseURL: '',
  timeout: 20000,
})

const MAX_RETRY = 2
const RETRY_BASE_MS = 400

http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('manju_token') || ''
  if (token) cfg.headers.Authorization = 'Bearer ' + token
  return cfg
})

http.interceptors.response.use(
  (res) => res.data,
  async (err) => {
    const cfg = err.config || {}
    const status = err.response && err.response.status

    // token 过期：只广播事件，跳转和提示交给 App（避免这里 import router 造成循环依赖）
    if (status === 401) {
      try {
        window.dispatchEvent(new CustomEvent('manju:unauthorized'))
      } catch (e) {
        console.warn('[前端] 无法广播未授权事件', e)
      }
    }

    // GET 才自动重试：写操作重试可能重复提交（幂等有后端 key 兜底，但前端不主动冒险）
    const retryable =
      cfg.method &&
      cfg.method.toLowerCase() === 'get' &&
      (!err.response || err.code === 'ECONNABORTED') &&
      (cfg.__retry || 0) < MAX_RETRY
    if (retryable) {
      cfg.__retry = (cfg.__retry || 0) + 1
      const wait = RETRY_BASE_MS * Math.pow(2, cfg.__retry - 1)
      console.warn(`[前端] 请求失败，${wait}ms 后重试（${cfg.__retry}/${MAX_RETRY}）：${cfg.url}`)
      await new Promise((r) => setTimeout(r, wait))
      return http.request(cfg)
    }

    const msg = err?.response?.data?.detail || err?.message || '请求失败'
    return Promise.reject(new Error(msg))
  },
)

const enc = encodeURIComponent

export const api = {
  // 项目 / 任务
  projects: () => http.get('/api/projects'),
  jobs: (limit = 10) => http.get('/api/jobs', { params: { limit } }),
  createJob: (payload) => http.post('/api/jobs', payload),
  jobProgress: (id) => http.get('/api/jobs/' + id + '/progress'),
  cancelJob: (id) => http.post('/api/jobs/' + id + '/cancel'),
  queue: () => http.get('/api/jobs/queue'),
  setConcurrency: (n) => http.post('/api/jobs/concurrency', { max_concurrent: n }),
  // 素材 / 审核
  assets: (name, chapter) => http.get('/api/assets/' + enc(name) + '/' + chapter),
  reviewList: (name, chapter) => http.get('/api/review/' + enc(name) + '/' + chapter),
  reviewToggle: (name, chapter, shot, body = {}) =>
    http.post('/api/review/' + enc(name) + '/' + chapter + '/' + shot, body),
  // 章节 / 日志 / 版本
  chapterDetail: (name, chapter) => http.get('/api/projects/' + enc(name) + '/' + chapter),
  logs: (name, chapter) => http.get('/api/projects/' + enc(name) + '/' + chapter + '/logs'),
  versions: (name, chapter) => http.get('/api/versions/' + enc(name) + '/' + chapter),
  retryChapter: (name, chapter) => http.post('/api/projects/' + enc(name) + '/' + chapter + '/retry', {}),
  // 账本 / 审计 / 巡检
  spend: () => http.get('/api/spend'),
  usage: () => http.get('/api/usage'),
  audit: (name, chapter) => http.get('/api/audit/' + enc(name) + '/' + chapter),
  statecheck: (name, chapter) => http.get('/api/statecheck/' + enc(name) + '/' + chapter),
  // 记忆 / 设置
  memory: (name) => http.get('/api/memory/' + enc(name)),
  settings: () => http.get('/api/settings'),
  saveSettings: (values) => http.post('/api/settings', { values }),
  // 系统 / 插件 / 回收站 / 3D
  health: () => http.get('/api/health'),
  gpu: () => http.get('/api/gpu'),
  plugins: () => http.get('/api/plugins'),
  trash: () => http.get('/api/trash'),
  restoreTrash: (id) => http.post('/api/trash/' + enc(id) + '/restore', {}),
  deleteTrash: (id) => http.delete('/api/trash/' + enc(id)),
  scenes3d: () => http.get('/api/3d/scenes'),
  // 操作审计（谁改了什么，只记写操作）
  auditLog: (params) => http.get('/api/audit-log', { params }),
  // 电台（音频节目）
  radioProviders: () => http.get('/api/radio/providers'),
  radioSchema: () => http.get('/api/radio/schema'),
  radioRender: (body) => http.post('/api/radio/render', body),
  // 鉴权
  authStatus: () => http.get('/api/auth/status'),
  login: (username, password) => http.post('/api/auth/login', { username, password }),
  logout: () => http.post('/api/auth/logout', {}),
}

export default http
