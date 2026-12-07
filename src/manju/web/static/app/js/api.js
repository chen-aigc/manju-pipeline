/**
 * 接口层：所有对后端的请求都从这里走。
 *
 * 为什么集中：
 *   旧前端 index.html 里有 55 处裸 fetch，每处自己拼 header、自己处理错误，
 *   认证头漏加过一次，报错格式也各不相同。集中之后只有这一处需要改。
 */

const TOKEN_KEY = 'manju_token';

// 从 localStorage 取登录 token（隐私模式下返回空串）。
export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || '';
  } catch (e) {
    return '';
  }
}

// 存/删登录 token。传空值等于登出。
export function setToken(t) {
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t);
    else localStorage.removeItem(TOKEN_KEY);
  } catch (e) { /* 隐私模式下 localStorage 不可用，忽略 */ }
}

// 组请求头：默认 JSON，有 token 就带上 Authorization。
export function authHeaders(extra) {
  const h = Object.assign({ 'Content-Type': 'application/json' }, extra || {});
  const t = getToken();
  if (t) h['Authorization'] = 'Bearer ' + t;
  return h;
}

/**
 * 统一请求。
 *
 * 返回 JSON；失败时抛错，错误信息优先取后端返回的 detail。
 */
export async function api(url, opt) {
  const o = Object.assign({}, opt || {});
  o.headers = authHeaders(o.headers);

  let r;
  try {
    r = await fetch(url, o);
  } catch (e) {
    throw new Error('网络错误：' + e.message);
  }

  if (!r.ok) {
    let msg = String(r.status);
    try {
      const j = await r.json();
      msg = j.detail || JSON.stringify(j);
    } catch (e) {
      // 非 JSON 错误体，用状态码
    }
    throw new Error(msg);
  }

  // 204 或空响应
  const text = await r.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch (e) {
    return text;
  }
}

export const get = (url) => api(url);
export const post = (url, body) => api(url, {
  method: 'POST',
  body: body === undefined ? undefined : JSON.stringify(body),
});

/* ---------------- 常用接口（按资源分组） ---------------- */

export const Projects = {
  list: () => get('/api/projects'),
  detail: (name) => get('/api/projects/' + encodeURIComponent(name)),

  /**
   * 重跑一集里「缺的/失败的」项。
   *
   * body.only_bad = true 时只处理人工标成废图的镜，不动其他项 ——
   * 审核页的「重跑废图」按钮用这个，避免手滑把整集重跑一遍白花钱。
   */
  retry: (name, chapter, body) =>
    post('/api/projects/' + encodeURIComponent(name) + '/' + chapter + '/retry',
      body || {}),
};

export const Health = {
  status: () => get('/api/health'),
};

export const Stats = {
  summary: () => get('/api/stats'),
};

export const Auth = {
  status: () => get('/api/auth/status'),
  login: (username, password) =>
    post('/api/auth/login', { username, password }),
  logout: () => post('/api/auth/logout'),
  // 开关鉴权。注意这个接口本身需要 user.write 权限 ——
  // 鉴权关闭时中间件把所有人当 admin，所以关着也能开；
  // 但一旦开启，就只有管理员能再关掉。
  setEnabled: (on) => post('/api/auth/enabled', { enabled: !!on }),
};

export const Jobs = {
  list: (limit) => get('/api/jobs' + (limit ? '?limit=' + limit : '')),
  detail: (id) => get('/api/jobs/' + encodeURIComponent(id)),
  queue: () => get('/api/jobs/queue'),
  progressAll: () => get('/api/progress/all'),
  progress: (id, full) =>
    get('/api/jobs/' + encodeURIComponent(id) + '/progress'
      + (full ? '?full=true' : '')),
  cancel: (id) => post('/api/jobs/' + encodeURIComponent(id) + '/cancel'),
  setPriority: (id, priority) =>
    post('/api/jobs/' + encodeURIComponent(id) + '/priority', { priority }),
  setConcurrency: (n) => post('/api/jobs/concurrency', { max_concurrent: n }),
  submit: (body) => post('/api/jobs', body),
};

export const Logs = {
  /** 跨集汇总日志 */
  project: (name, limit) =>
    get('/api/logs/' + encodeURIComponent(name)
      + (limit ? '?limit=' + limit : '')),
  /** 单集日志 */
  chapter: (name, chapter, limit) =>
    get('/api/projects/' + encodeURIComponent(name) + '/' + chapter + '/logs'
      + (limit ? '?limit=' + limit : '')),
};

export const ProjectInfo = {
  detail: (name) => get('/api/projects/' + encodeURIComponent(name)),
};

export const Chapter = {
  projects: () => get('/api/projects'),
  detail: (name, chapter) =>
    get('/api/projects/' + encodeURIComponent(name) + '/' + chapter),
};

export const Spend = {
  summary: () => get('/api/spend'),
};

export const Usage = {
  list: () => get('/api/usage'),
  reportStatus: () => get('/api/usage/report/status'),
  report: (records) => post('/api/usage/report', { records }),
};

export const Gpu = {
  status: () => get('/api/gpu'),
};

export const Alerts = {
  list: () => get('/api/alerts'),
  ack: (id) => post('/api/alerts/' + encodeURIComponent(id) + '/ack'),
};

export const Resources = {
  list: () => get('/api/resources'),
  policy: () => get('/api/resources/policy'),
  cleanup: (body) => post('/api/resources/cleanup', body),
};

export const Trash = {
  list: () => get('/api/trash'),
  purgeExpired: () => post('/api/trash/purge-expired'),
};

export const Snapshots = {
  list: (name) => get('/api/snapshots/' + encodeURIComponent(name)),
};

export const Settings = {
  get: () => get('/api/settings'),
  save: (values) => post('/api/settings', values),
};

export const Style = {
  get: () => get('/api/style'),
  setPreset: (preset) => post('/api/style', { preset }),
  setSuffix: (suffix) => post('/api/style', { suffix }),
};

export const Plugins = {
  list: () => get('/api/plugins'),
  capabilities: () => get('/api/capabilities'),
};

export const Memory = {
  get: (name) => get('/api/memory/' + encodeURIComponent(name)),
  update: (name, payload) =>
    post('/api/memory/' + encodeURIComponent(name), payload),
};

export const Versions = {
  get: (name, chapter) =>
    get('/api/versions/' + encodeURIComponent(name) + '/' + chapter),
};

export const Assets = {
  // list 和 get 是**同一个端点**（返回该项目/章节的全部镜头素材）。
  // 保留两个名字是为了让调用点读起来符合语义：
  //   audit（人工过图）在「列一遍有哪些镜」→ list
  //   assets（素材页）在「取这一章的素材整体」→ get
  // 2026-12-07 审核页报 "Assets.list is not a function"：拆模块时只留了 get，
  // 调用点没跟着改，补回 list 别名（并加 test_frontend_api_calls 防再犯）。
  list: (name, chapter) =>
    get('/api/assets/' + encodeURIComponent(name) + '/' + chapter),
  get: (name, chapter) =>
    get('/api/assets/' + encodeURIComponent(name) + '/' + chapter),
  detail: (name, chapter, shotId) =>
    get('/api/assets/' + encodeURIComponent(name) + '/' + chapter
      + '/' + encodeURIComponent(shotId)),
  replace: (name, chapter, shotId, variantIndex) =>
    post('/api/assets/' + encodeURIComponent(name) + '/' + chapter
      + '/' + encodeURIComponent(shotId) + '/replace',
    { variant: variantIndex }),
  restore: (name, chapter, shotId) =>
    post('/api/assets/' + encodeURIComponent(name) + '/' + chapter
      + '/' + encodeURIComponent(shotId) + '/restore'),
};

export const Story = {
  get: (name, chapter) =>
    get('/api/projects/' + encodeURIComponent(name) + '/' + chapter + '/story'),
};

export const Users = {
  list: () => get('/api/users'),
};

export const ThreeD = {
  scenes: () => get('/api/3d/scenes'),
  render: (body) => post('/api/3d/render', body),
};

export const Radio = {
  providers: () => get('/api/radio/providers'),
  schema: () => get('/api/radio/schema'),
  render: (body) => post('/api/radio/render', body),
};

export const Audit = {
  chapter: (name, chapter) =>
    get('/api/audit/' + encodeURIComponent(name) + '/' + chapter),
};

/**
 * 状态体检：核对 state.json 的记录和磁盘实际文件是否一致。
 *
 * 为什么需要（2026-11-27 真实事故）：
 *   断剑月白第 1 集的 state.json 是 11-20 的旧版（41 项），
 *   而 11-26 真实跑完写的是 114 项 —— 22 个配音项在记录里查不到。
 *   数据文件没丢，但下次重跑会以为「没做过」而重复生成：
 *   出图一项 ¥0.20，视频一项 ¥4，整集重跑可能几十上百块。
 *
 * 自动备份解决不了 —— 备份只能回滚，不会告诉你「现在这份是旧的」。
 */
export const StateCheck = {
  chapter: (name, chapter) =>
    get('/api/statecheck/' + encodeURIComponent(name) + '/' + chapter),
};

/**
 * 废图标记（人工审核）。
 *
 * 自动检查抓不到两类问题，只能靠人看：
 *   1. 结构崩坏 —— IP-Adapter 权重过高时画面变双脸/涂抹块，
 *      方差检测和切头检测都判合格（实测 6 个 seed 有 1 张完全没脸，照样过关）
 *   2. 细节漂移 —— 同一角色发色从深青黑变亮青绿，技术上没毛病但观众看得出换人
 *
 * 标完之后只需重跑被标的镜，不用整集重跑（一集 40 镜重跑要几十块）。
 */
export const Review = {
  list: (name, chapter) =>
    get('/api/review/' + encodeURIComponent(name) + '/' + chapter),

  // bad 不传 = 有就取消、没有就标记（前端一次点击用这个）
  toggle: (name, chapter, shot, body) =>
    post('/api/review/' + encodeURIComponent(name) + '/' + chapter + '/' + shot,
      body || {}),

  mark: (name, chapter, shot, reason) =>
    post('/api/review/' + encodeURIComponent(name) + '/' + chapter + '/' + shot,
      { bad: true, reason: reason || '' }),

  unmark: (name, chapter, shot) =>
    post('/api/review/' + encodeURIComponent(name) + '/' + chapter + '/' + shot,
      { bad: false }),

  clear: (name, chapter) =>
    api('/api/review/' + encodeURIComponent(name) + '/' + chapter,
      { method: 'DELETE' }),
};
