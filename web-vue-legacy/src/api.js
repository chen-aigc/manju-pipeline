import axios from 'axios'

// 接口层：和 legacy 版保持同一套约定（token 放 localStorage 的 manju_token），
// 这样新旧前端可以共用同一个后端会话，切换时不用重新登录。
const http = axios.create({ baseURL: '', timeout: 20000 })

http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('manju_token') || ''
  if (token) cfg.headers.Authorization = 'Bearer ' + token
  return cfg
})

http.interceptors.response.use(
  (res) => res.data,
  (err) => Promise.reject(new Error(err?.response?.data?.detail || err?.message || '请求失败')),
)

const enc = encodeURIComponent

export const api = {
  // 基础
  health: () => http.get('/api/health'),
  stats: () => http.get('/api/stats'),
  estimate: (body) => http.post('/api/estimate', body),
  // 项目 / 任务
  projects: () => http.get('/api/projects'),
  jobs: (limit = 10) => http.get('/api/jobs', { params: { limit } }),
  job: (id) => http.get('/api/jobs/' + id),
  jobProgress: (id) => http.get('/api/jobs/' + id + '/progress'),
  createJob: (payload) => http.post('/api/jobs', payload),
  cancelJob: (id) => http.post('/api/jobs/' + id + '/cancel'),
  queue: () => http.get('/api/jobs/queue'),
  progressAll: () => http.get('/api/progress/all'),
  // 素材 / 批量 / 人工 / 素材包
  assets: (name, ch) => http.get('/api/assets/' + enc(name) + '/' + ch),
  assetDetail: (name, ch, shot) => http.get('/api/assets/' + enc(name) + '/' + ch + '/' + shot),
  restoreVariant: (name, ch, shot, version) =>
    http.post('/api/assets/' + enc(name) + '/' + ch + '/' + shot + '/restore', { version }),
  batchPreview: (name, ch, body) => http.post('/api/batch/' + enc(name) + '/' + ch + '/preview', body),
  batchExec: (name, ch, body) => http.post('/api/batch/' + enc(name) + '/' + ch + '/execute', body),
  organizeManual: (name, ch) => http.post('/api/manual/organize', { project: name, chapter: ch }),
  exportPack: (name, ch) => http.post('/api/pack/export', { project: name, chapter: ch }),
  // 章节 / 日志 / 剧情 / 版本 / 快照
  chapterDetail: (name, ch) => http.get('/api/projects/' + enc(name) + '/' + ch),
  logs: (name, ch) => http.get('/api/projects/' + enc(name) + '/' + ch + '/logs'),
  story: (name, ch) => http.get('/api/projects/' + enc(name) + '/' + ch + '/story'),
  versions: (name, ch) => http.get('/api/versions/' + enc(name) + '/' + ch),
  snapshots: (name) => http.get('/api/snapshots/' + enc(name)),
  createSnapshot: (name, body) => http.post('/api/snapshots/' + enc(name), body),
  restoreSnapshot: (name, dir) => http.post('/api/snapshots/' + enc(name) + '/' + enc(dir) + '/restore', {}),
  deleteSnapshot: (name, dir) => http.delete('/api/snapshots/' + enc(name) + '/' + enc(dir)),
  // 审核 / 巡检
  audit: (name, ch) => http.get('/api/audit/' + enc(name) + '/' + ch),
  projectAudit: (name, ch) => http.get('/api/projects/' + enc(name) + '/' + ch + '/audit'),
  runAudit: (name, ch, mode, cutoff) =>
    http.post('/api/projects/' + enc(name) + '/' + ch + '/audit?mode=' + mode + '&cutoff=' + cutoff),
  statecheck: (name, ch) => http.get('/api/statecheck/' + enc(name) + '/' + ch),
  // 记忆 / 设置
  memory: (name) => http.get('/api/memory/' + enc(name)),
  settings: () => http.get('/api/settings'),
  saveSettings: (values) => http.post('/api/settings', { values }),
  // 账本
  spend: () => http.get('/api/spend'),
  usage: () => http.get('/api/usage'),
  // 回收站 / 资源 / 用户
  trash: () => http.get('/api/trash'),
  restoreTrash: (id) => http.post('/api/trash/' + enc(id) + '/restore', {}),
  deleteTrash: (id) => http.delete('/api/trash/' + enc(id)),
  resources: () => http.get('/api/resources'),
  resourcesCleanup: () => http.post('/api/resources/cleanup', {}),
  users: () => http.get('/api/users'),
  createUser: (body) => http.post('/api/users', body),
  patchUser: (name, body) => http.patch('/api/users/' + enc(name), body),
  setUserPassword: (name, password) => http.post('/api/users/' + enc(name) + '/password', { password }),
  deleteUser: (name) => http.delete('/api/users/' + enc(name)),
  // 3D / 插件
  gpu: () => http.get('/api/gpu'),
  plugins: () => http.get('/api/plugins'),
  scenes3d: () => http.get('/api/3d/scenes'),
  render3d: (body) => http.post('/api/3d/render', body),
  // 鉴权
  authStatus: () => http.get('/api/auth/status'),
  login: (username, password) => http.post('/api/auth/login', { username, password }),
  logout: () => http.post('/api/auth/logout', {}),
  me: () => http.get('/api/auth/me'),
}

export default http
