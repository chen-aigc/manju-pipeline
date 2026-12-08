# 前端：原生 JS → Vue3 的渐进式迁移

> 为什么要迁移、怎么迁、迁到什么程度 —— 以及**为什么不是一次性重写**。

---

## 一、现状（迁移前）

```
src/manju/web/static/app/js/   27 个 ES module / 7,103 行 / 零构建 / 零 npm 依赖
src/manju/web/static/legacy/   222 KB 单文件（旧版兜底）
后端                            FastAPI，139 个 REST 接口（前后端已解耦）
```

**结论：接口不动，只换渲染层** —— 这是最容易迁移的形态，风险主要在「别把零构建的部署优势丢掉」。

## 二、迁移策略：Strangler（绞杀者）而不是大爆炸

```
① 新建 frontend/（Vue3 + Vite + Element Plus + axios + vue-router）
② 先迁一个页面（素材管理），旧页面继续跑
③ 构建产物落到 src/manju/web/static/vue/，FastAPI 直接托管
④ 新页面逐步替换旧页面，随时可回退
```

**为什么不全量重写**：
- 27 个模块里有大量边界逻辑（轮询、错误重试、权限），一次性重写等于重测一遍
- 零构建部署在客户机器上是优势，迁移期必须保留旧路径
- 渐进式迁移本身就是面试可讲的判断：**迁移的风险控制**比「我会 Vue」值钱

## 三、已经迁完的（2026-12-08：18/18 页，全部迁完）

| 页面 | 路由 | 功能 |
|---|---|---|
| 总览 | `#/` | 新建剧集（项目/集数/镜头数/阶段/选题）、项目卡片（含封面）、最近任务（状态/阶段/进度条） |
| 素材 | `#/assets` | 项目+集数选择、40 镜网格、静帧预览、变体数、汇总（有图/有视频） |
| 审核 | `#/audit` | 逐镜标废/取消标废（接 `/api/review`），标废后只重跑这些镜 |
| 章节 | `#/chapter` | 成片信息（大小/分辨率/4K/成本）、视频播放器、阶段记录表、一键重跑本集 |
| 日志 | `#/logs` | 147 条运行事件、按阶段筛选、状态标签（ok/degraded/failed）、耗时与逐条成本 |
| 登录 | `#/login` | 用户名+密码登录、鉴权状态提示；未开鉴权时可一键进入；token 存 localStorage 供路由守卫 |
| 记忆库 | `#/memory` | 角色（外貌提示词/seed/首现镜/处境）、道具、地点三张表；说明「改这里等于改角色长什么样」 |
| 设置 | `#/settings` | 从 `/api/settings` 读参数并按组展示（供应商/预算/输出风格/行为开关），保存走 POST |
| 队列 | `#/queue` | 运行中/排队中任务、最大并发可改（POST /api/jobs/concurrency）、单任务取消 |
| 版本 | `#/versions` | 剧本版本数/最新版本（ID/原因/时间/sha1）+ 项目快照列表（图片数/包含文件） |
| 账单 | `#/spend` | usage.db 真实扣费：今日/近 N 天/调用数/单次均价、按天表、最近 50 条调用明细 |
| 审计 | `#/audit-report` | 整集一致性审核：OK/WARN/FAIL 计数 + 逐镜离群分数与图（批内找异类，不看绝对阈值） |
| 报告 | `#/report` | 交付检查单（素材/审核/成本/成片）+ 关键数字；成本从 logs 的 cost_si 累加（实测 ¥8.17） |
| 系统 | `#/system` | /api/health + /api/gpu（显存/利用率/温度/功耗）+ 各环节可用实现 |
| 插件 | `#/plugins` | /api/plugins：各类实现的接口规范校验（不合规会红） |
| 巡检 | `#/statecheck` | 状态体检：state.json vs 磁盘实际（错/警/讯 + 问题清单） |
| 回收站 | `#/trash` | 删除批次 + 恢复/彻底删（防误删，也防勒索） |
| 3D | `#/3d` | 场景列表 + 可用状态（默认关，Blender 路径不对会提示） |

**关键实现点**：

```js
// ① 鉴权沿用旧约定：localStorage 里的 token → Authorization: Bearer
http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('manju_token') || ''
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

// ② 后端返回磁盘绝对路径（D:\...），浏览器打不开 → 换成 /media 静态路由
return '/media/' + encodeURIComponent(name) + '/chapter_' + ch + '/images/' + file.name

// ③ 后端 job.progress 是 {done,total}，不是百分比 → 前端算
const pct = (row) => row.progress?.total ? Math.round(row.progress.done / row.progress.total * 100) : 0

// ④ hash 路由：挂 /static/vue/ 下刷新也能用，服务端不需要 rewrite
createRouter({ history: createWebHashHistory(), ... })
```

## 四、开发和构建

```bash
cd frontend
npm install            # 走 .npmrc 里的 npmmirror 镜像
npm run dev            # http://localhost:5173，/api 代理到 127.0.0.1:8501
npm run build          # 产物 → ../src/manju/web/static/vue/
```

访问：`http://127.0.0.1:8501/static/vue/index.html#/`

## 四点半、体积优化：全量引入 → 按需引入

| | 全量引入 | 按需引入（unplugin-*） | 变化 |
|---|---|---|---|
| JS（未压缩） | 1,137 KB | 565 KB（vue 111 + app 454） | **-50%** |
| JS（gzip） | 378 KB | 199 KB | **-47%** |
| CSS（未压缩） | 365 KB | 117 KB | **-68%** |
| CSS（gzip） | 49 KB | 17 KB | **-66%** |

做法与坑：
- unplugin-vue-components + unplugin-auto-import + ElementPlusResolver → 组件和样式按需
- **不要把 element-plus 写进 manualChunks**：一开始这么干，结果整包被打进来，
  体积没降（946 KB）—— tree-shaking 被 manualChunks 抵消了。只把 vue 运行时拆出去才对。
- 语言包（zh-cn）不再全局注册，避免把整包带进来；后续用 el-config-provider 局部挂。

## 五、已知取舍（写清楚，别当没发生）

| 取舍 | 说明 |
|---|---|
| 打包体积 | Element Plus 全量引入 ≈ 1.1 MB JS（gzip 378 KB）；稳定后再做按需引入 |
| 仍需 node 构建 | 迁移期两套前端并存；「零构建」的优势只在旧路径保留 |
| 未做鉴权页 | 目前复用旧登录，Vue 侧只读 token；登录页后续再迁 |
| 密码找回 / 多用户 | 仍是单用户模型（旧版也一样）；多人协作要迁到数据库会话 |

## 六、下一步

```
1. 迁「章节详情」「日志」两页（数据依赖最重，最有说服力）
2. Element Plus 按需引入，目标 < 400 KB gzip
3. 登录页迁移 + token 刷新
4. 旧前端在 2 周内保持可用，之后按页面逐个下线
```

---

## 四点半二、文案本地化

后端只给英文 id（`deepseek` / `doubao` / `jimeng` / `rhythm` …），
页面要显示中文就得按 id 查表，所以单独抽了 `frontend/src/labels.js`：

- `PROVIDER_LABELS`：实现的中文名 + 来源（即梦（火山）、可灵（快手）、海螺 MiniMax…）
- `ENUM_OPTIONS`：枚举参数翻成带取舍说明的选项（草稿（便宜快）/ 精修；SD1.5（快）/ SDXL（画质好））
- `providerLabel(id)`：没收录的退回原 id，不会显示空白

设置页的下拉显示「中文名（id）」——既可读，又能对着日志/接口追溯。

## 附：截图（2026-12-08 实跑真实项目数据）

```
总览：新建剧集表单 + 项目卡片（含封面缩略图）+ 最近任务进度
素材：40 镜网格（真实分镜图）+ 有图/有视频汇总
审核：逐镜标废按钮 + 已标废计数
```

