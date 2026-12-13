# 前端：原生 JS → Vue3 的渐进式迁移

> 为什么要迁、怎么迁、迁到什么程度、迁完又修了什么 —— 以及**为什么不是一次性重写**。

---

## 一、现状（迁移前）

```
src/manju/web/static/app/js/   27 个 ES module / 7,103 行 / 零构建 / 零 npm 依赖
src/manju/web/static/legacy/   222 KB 单文件（旧版兜底）
后端                            FastAPI，140 个 REST 接口（前后端已解耦）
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

## 三、4 套前端并存（当前状态）

| 前端 | 位置 | 页面数 | 产物 | 入口 |
|---|---|---|---|---|
| **Element Plus 版（默认）** | `frontend/` | 18 页 + 登录页 | `src/manju/web/static/vue/` | `GET /` → 307 → `/static/vue/index.html` |
| 保真版（legacy 移植） | `web-vue-legacy/` | 17 页 | `src/manju/web/static/vue-legacy/` | `MANJU_WEB_ENTRY=parity` |
| 原生 JS 版（旧） | `src/manju/web/static/app/` | 27 模块 | 零构建 | `MANJU_WEB_ENTRY=legacy` |
| 单文件兜底 | `src/manju/web/static/legacy/` | 1 文件 | 222 KB | 构建产物缺失时自动回落 |

切换方式、回退路径见 `docs/前端切换默认入口.md`。

## 四、已经迁完的页面（18/18）

| 页面 | 路由 | 关键功能 |
|---|---|---|
| 总览 | `#/` | 新建剧集（项目/集数/镜头数/阶段/选题）、项目卡片（含封面）、最近任务 |
| 素材 | `#/assets` | 项目+集数选择、40 镜网格、静帧预览、变体数、汇总（有图/有视频） |
| 审核 | `#/audit` | 逐镜标废/取消标废（`/api/review`），标废后只重跑这些镜 |
| 报告 | `#/report` | 交付检查单（素材/审核/成本/成片）+ 关键数字 |
| 章节 | `#/chapter` | 成片信息（大小/时长/分辨率/清晰度/成本）、播放器、阶段记录（聚合+明细）、重跑本集 |
| 日志 | `#/logs` | 运行事件、按阶段筛选、状态标签（中文）、耗时与逐条成本 |
| 审计 | `#/audit-report` | 整集一致性审核：OK/WARN/FAIL 计数 + 逐镜离群分数与图 |
| 版本 | `#/versions` | 剧本版本（ID/原因/时间/sha1）+ 项目快照列表 |
| 记忆库 | `#/memory` | 角色（外貌提示词/seed/首现镜/处境）、道具、地点三张表 |
| 账单 | `#/spend` | usage.db 真实扣费：今日/近 N 天/调用数/均价、按天表、最近明细 |
| 队列 | `#/queue` | 运行中/排队中任务、最大并发可改、单任务取消 |
| 巡检 | `#/statecheck` | 状态体检：state.json vs 磁盘实际（错/警/讯 + 问题清单） |
| 设置 | `#/settings` | 分组展示参数；供应商是下拉（只列已注册实现），保存写回 .env |
| 系统 | `#/system` | /api/health + /api/gpu + 各环节可用实现（插件名中文） |
| 插件 | `#/plugins` | /api/plugins：各类实现的接口规范校验（不合规会红） |
| 回收站 | `#/trash` | 删除批次 + 恢复/彻底删 |
| 3D 场景 | `#/3d` | Blender 状态诊断、场景清单、参数/运镜、预检查、渲染、首帧预览 |
| 电台 | `#/radio` | 节目信息、分段编辑（口播/垫乐/音效/静默）、校验估时长、渲染这一期 |
| 登录 | `#/login` | 用户名+密码；token 存 localStorage 供路由守卫 |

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

## 五、开发和构建

```bash
cd frontend
npm install            # 走 .npmrc 里的 npmmirror 镜像
npm run dev            # http://localhost:5173，/api 代理到 127.0.0.1:8501
npm run build          # 产物 → ../src/manju/web/static/vue/
```

访问：`http://127.0.0.1:8501/static/vue/index.html#/`

## 六、体积优化：全量引入 → 按需引入

| | 全量引入 | 按需引入（unplugin-*） | 变化 |
|---|---|---|---|
| JS（未压缩） | 1,137 KB | 644 KB（vue 111 + 应用 533） | **-43%** |
| JS（gzip） | 378 KB | 224 KB（43 + 180） | **-41%** |
| CSS（未压缩） | 365 KB | 131 KB | **-64%** |
| CSS（gzip） | 49 KB | 18 KB | **-63%** |

做法与坑：

- unplugin-vue-components + unplugin-auto-import + ElementPlusResolver → 组件和样式按需
- **不要把 element-plus 写进 manualChunks**：一开始这么干，结果整包被打进来，
  体积没降（946 KB）—— tree-shaking 被 manualChunks 抵消了。只把 vue 运行时拆出去才对。
- 语言包（zh-cn）不再全局注册，避免把整包带进来；后续用 el-config-provider 局部挂。

## 七、文案本地化（后端给 id，前端翻中文）

后端只给英文 id（`deepseek` / `doubao` / `jimeng` / `ok` / `degraded` …），页面显示前统一走 `frontend/src/labels.js`：

| 映射 | 用在哪 |
|---|---|
| `PROVIDER_LABELS`（49 个 id）+ `providerLabel(id)` | 系统页「各环节可用实现」、日志页实现列、章节页阶段记录 |
| `STAGE_CN` + `stageLabel(id)` | 首页/队列/日志/章节的阶段列 |
| `STATUS_CN` + `statusLabel(id)` | 日志状态列（ok→成功、degraded→降级…） |
| `ENUM_OPTIONS` | 设置页枚举（草稿/精修、SD1.5/SDXL…） |

**「没收录就退回原 id」是刻意的** —— 宁可在界面上看到 `xxx`，也不显示空白让人以为功能坏了。
系统页的插件标签用自定义 `span.plug-chip` 而不是 `el-tag`：
实测 `el-tag` 放在 `el-descriptions-item` 默认插槽里会渲染成空标签。

## 八、迁移之后修掉的真 bug（都是迁移后暴露的）

| 问题 | 根因 | 修法 |
|---|---|---|
| 章节页「时长 / 分辨率」永远是 `-` | `chapters.py` 写 `from ..tts import ...`，指向不存在的 `manju.web.tts`，ImportError 被 `except: pass` 吞掉 | 改成 `...tts`（三个点）；新增 `tests/test_router_imports.py` 用 find_spec 校验所有路由相对导入 |
| 设置页「点保存没反应」 | 前端发 `{"values": {...}}`，后端只认扁平 payload，过滤后 `written` 为空 | 后端兼容两种请求体；新增 `tests/test_settings_write.py` |
| 系统页插件标签空白 | `el-tag` 在 descriptions 插槽里渲染异常 | 换自定义 `span.plug-chip` |
| 阶段记录 75 行「视频 null degraded」看不懂 | 直接把后端 records 原样摊开 | 先按「阶段/实现/状态」聚合，明细折叠；实现名/状态全部中文化 |
| 3D 渲染整段几乎全透明 | 相机角度没转弧度 + 场景自带运镜没清 | `math.radians()` + `animation_data_clear()`；详见 `docs/3D场景渲染.md` |

## 八点五、迁移之后新增的运营能力（2026-12-10）

前端除了页面，还接了三个「给团队用」的能力：

| 能力 | 前端位置 | 后端 |
|---|---|---|
| 操作审计（谁改了什么） | 系统页「最近操作」卡片 + 五种筛选（人/方法/时间窗/接口/只看失败） | 中间件写 `logs/audit.jsonl`，`GET /api/audit-log` |
| 任务归属（谁的任务） | 队列页两个表新增「发起人」列 | `Job.owner`，取消时 `_owner_guard()` 校验 |
| 服务看门狗 | `/api/health` 带 `watchdog` 字段（alive/age/jobs_running） | 心跳线程 + 外部脚本 + 飞书告警 |

## 九、已知取舍（写清楚，别当没发生）

| 取舍 | 说明 |
|---|---|
| 打包体积 | 按需引入后 gzip 224 KB；再优化空间不大（Element Plus 组件本身占大头） |
| 仍需 node 构建 | 三套前端并存，构建产物入库；「零构建」的优势只在旧路径保留 |
| 保真版维护成本 | `web-vue-legacy/` 是当初「保真移植」的备份，后续新功能只进默认版 |
| 电台页 | 后端插件一直在，前端页面 2026-12-09 加回（删后端牵动注册表/接口数，风险不划算） |
| 密码找回 / 多用户 | 仍是单用户模型（旧版也一样）；多人协作要迁到数据库会话 |

## 十、下一步（还没做）

```
1. 19 页人工点一遍，把交互细节的毛病记下来
2. 旧前端（app/）在确认稳定后归档，只留默认版 + 保真版两条回退路径
3. 图片/大文件走缩略图接口（目前素材页直接拉原图，40 镜首屏偏慢）
4. 更多页面接入「批量操作」（目前只有审核页支持逐镜标废）
```

---

## 十、前端容灾（2026-12-13 补）

> 后端有重试/熔断/断点续跑/看门狗；前端原本只有「错误提示」。
> 这一轮把「每个页面都该有、但写进每个页面必然漏」的东西集中补齐。

**集中在一个模块**：`frontend/src/resilience.js`（页面只管业务，容灾全站统一）

| 能力 | 实现 | 效果 |
|---|---|---|
| 全局错误兜底 | `app.config.errorHandler` + `window.error` + `unhandledrejection` | 组件崩溃/未捕获异常弹提示，**不再白屏**，只能靠刷新 |
| 401 自动登出 | api.js 广播 `manju:unauthorized` → App 清 token、跳登录（带 redirect） | token 过期有引导，不再每页「请求失败」 |
| GET 自动重试 | 网络错误/超时重试 2 次（400ms/800ms 退避） | 网络抖一下不用手动刷新；写操作不自动重试 |
| 轮询自动刷新 | `usePolling(fn, 3000)`：页面隐藏暂停、卸载清理、上次未完不叠加 | 队列页 3 秒自动刷新（实测 12 秒窗口发了 3 次请求） |
| 危险操作确认 | `ElMessageBox.confirm`：取消任务、彻底删除、重跑本章 | 防手滑；文案写清后果（如「会产生模型调用费用」） |
| 网络状态提示 | `online` / `offline` 事件 | 断网/恢复都有明确提示 |

**为什么轮询要三个防呆**（都是踩过的）：
```
1. 上次没跑完不叠加 —— 慢接口 + 快轮询会把后端打爆
2. document.hidden 时暂停 —— 后台标签页不该继续请求
3. onUnmounted 清定时器 —— 切页面后旧请求继续发是泄漏
```

**验证方式**：
- 构建产物里检查关键标记（未授权事件/visibilitychange/确认文案）都在 bundle 里
- 真浏览器（Edge headless）打开队列页 12 秒，服务端访问日志收到 3 次 `/api/jobs/queue`
  —— 证明确实按 3 秒轮询，而不是「写了没生效」

**评估后不做的三项（2026-12-13 结论：当前阶段影响不大）**：

| 项 | 为什么不急 | 什么时候才该做 |
|---|---|---|
| 请求级 AbortController | 单机自用、切页场景少；轮询已用「未完不叠加」挡住堆积 | 多人同时用 / 请求变慢变多 |
| 断网写操作暂存重放 | 服务跑在本机 localhost，断网几乎等于服务挂；离线队列会把「写失败」变复杂 | 部署到云端、有移动端/弱网用户 |
| 骨架屏 | 现在 loading + 空状态够用，属于观感优化 | 首屏数据变多、要提升感知速度 |

判断标准：**这是体验优化，不是故障兜底** —— 兜底已经有了（重试/401/错误边界/轮询/确认）。
