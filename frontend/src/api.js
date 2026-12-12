import axios from 'axios'

// 统一出口：后端是 FastAPI，路径都在 /api 下；
// 鉴权走 localStorage 里的 token（和原生 JS 版保持同一套约定，方便新旧页面共存）。
const http = axios.create({
  baseURL: '',
  timeout: 20000,
})

http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('manju_token') || ''
  if (token) cfg.headers.Authorization = 'Bearer ' + token
  return cfg
})

http.interceptors.response.use(
  (res) => res.data,
  (err) => {
    const msg = err?.response?.data?.detail || err?.message || '请求失败'
    return Promise.reject(new Error(msg))
  },
)

const enc = encodeURIComponent

export const api = {
  // 项目
  projects: () => http.get('/api/projects'),
  // 任务
  jobs: (limit = 10) => http.get('/api/jobs', { params: { limit } }),
  createJob: (payload) => http.post('/api/jobs', payload),
  jobProgress: (id) => http.get('/api/jobs/' + id + '/progress'),
  cancelJob: (id) => http.post('/api/jobs/' + id + '/cancel'),
  // 素材
  assets: (name, chapter) => http.get('/api/assets/' + enc(name) + '/' + chapter),
  // 审核（标废/取消）
  reviewList: (name, chapter) => http.get('/api/review/' + enc(name) + '/' + chapter),
  reviewToggle: (name, chapter, shot, body = {}) =>
    http.post('/api/review/' + enc(name) + '/' + chapter + '/' + shot, body),
  // 章节详情 / 日志
  chapterDetail: (name, chapter) => http.get('/api/projects/' + enc(name) + '/' + chapter),
  logs: (name, chapter) => http.get('/api/projects/' + enc(name) + '/' + chapter + '/logs'),
  // 单集重跑
  retryChapter: (name, chapter) => http.post('/api/projects/' + enc(name) + '/' + chapter + '/retry', {}),
  // 鉴权
  authStatus: () => http.get('/api/auth/status'),
  login: (username, password) => http.post('/api/auth/login', { username, password }),
  logout: () => http.post('/api/auth/logout', {}),
  // 队列 / 版本 / 账单 / 审计
  queue: () => http.get('/api/jobs/queue'),
  setConcurrency: (n) => http.post('/api/jobs/concurrency', { max_concurrent: n }),
  versions: (name, chapter) => http.get('/api/versions/' + enc(name) + '/' + chapter),
  spend: () => http.get('/api/spend'),
  usage: (limit = 50) => http.get('/api/usage'),
  audit: (name, chapter) => http.get('/api/audit/' + enc(name) + '/' + chapter),
  // 记忆库 / 设置
  memory: (name) => http.get('/api/memory/' + enc(name)),
  settings: () => http.get('/api/settings'),
  saveSettings: (values) => http.post('/api/settings', { values }),
  // 健康
  health: () => http.get('/api/health'),
}

export default http
