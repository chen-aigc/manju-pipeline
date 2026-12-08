import axios from 'axios'

// 统一出口：后端是 FastAPI，路径都在 /api 下；
// 鉴权走 localStorage 里的 token（和原生 JS 版保持同一套约定，方便新旧页面共存）。
const http = axios.create({
  baseURL: '',
  timeout: 20000,
})

http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('manju_token') || ''
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

http.interceptors.response.use(
  (res) => res.data,
  (err) => {
    const msg = err?.response?.data?.detail || err?.message || '请求失败'
    return Promise.reject(new Error(msg))
  },
)

export const api = {
  // 项目
  projects: () => http.get('/api/projects'),
  // 任务
  jobs: (limit = 10) => http.get('/api/jobs', { params: { limit } }),
  createJob: (payload) => http.post('/api/jobs', payload),
  jobProgress: (id) => http.get(`/api/jobs/${id}/progress`),
  cancelJob: (id) => http.post(`/api/jobs/${id}/cancel`),
  // 素材
  assets: (name, chapter) => http.get(`/api/assets/${encodeURIComponent(name)}/${chapter}`),
  // 审核（标废/取消）
  reviewList: (name, chapter) => http.get(`/api/review/${encodeURIComponent(name)}/${chapter}`),
  reviewToggle: (name, chapter, shot, body = {}) =>
    http.post(`/api/review/${encodeURIComponent(name)}/${chapter}/${shot}`, body),
  // 单集重跑
  retryChapter: (name, chapter) =>
    http.post(`/api/projects/${encodeURIComponent(name)}/${chapter}/retry`, {}),
  // 健康
  health: () => http.get('/api/health'),
}

export default http
