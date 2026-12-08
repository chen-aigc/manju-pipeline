# web-vue-legacy：用「旧界面备份」做的保真 Vue 版

**目标**：把 legacy 单文件前端（`src/manju/web/static/legacy/index.html`，222 KB / 6,112 行 / 131 个函数）
原样迁移成 Vue3 工程，**视觉与导航顺序完全不变**；验证没问题后再决定是否替换默认入口。

## 为什么单独建一个工程，而不是改现有 `frontend/`

```
frontend/        18 页新设计的 Vue 版（素材/审核/账本/审计…），已经在用
web-vue-legacy/  保真版：复用 legacy 的 4 个 CSS + 18 个 view 的原始 HTML
```

- 两套互不干扰：新功能继续在 `frontend/`，保真版用来「平滑替换旧前端」
- 出问题一条命令切回旧前端（旧前端文件完全没动）

## 目录

```
web-vue-legacy/
├── src/
│   ├── App.vue          外壳：header + nav（顺序与 legacy 一致）+ 登录遮罩 + 主题切换
│   ├── router.js        18 条路由（hash 路由，挂静态目录刷新不 404）
│   ├── api.js           接口层（token 约定与 legacy 相同：localStorage['manju_token']）
│   ├── css/             直接复制 legacy 的 base/layout/components/responsive
│   └── views/*.vue      18 个页面：HTML 从 legacy 的 <section id="view-X"> 原样抽取
├── dist-legacy/         构建产物（已 gitignore）
└── vite.config.js       开发端口 5180，/api 代理到 8501
```

## 当前进度（2026-12-09）

| 状态 | 内容 |
|---|---|
| ✅ 已完成 | 工程骨架、18 个页面组件、导航/主题/登录壳、CSS 保真、构建通过 |
| ✅ 首页已接 | 统计条（/api/stats）、环境告警（/api/health 的 comfyui/llm）、新建剧集（模板按钮 / 镜头数双向联动 / 引擎选择折叠区 / POST /api/jobs 后跳进度页）、费用预估（6 档 tier + /api/estimate 明细与区间）、我的项目（封面+集数角标+点击进章节）、最近任务（状态 chip） |
| ✅ 进度页已接 | 任务标题/状态 chip/进度条/ETA、7 阶段条 + 阶段明细（含 19 异常）、成本明细、实时日志（events 末 40 条着色）、多集结果、任务队列（运行/排队/取消）、最近任务可点切换；2 秒轮询 + 终态自动停 + 页面隐藏时不请求 |
| ✅ 素材页已接 | 项目/集选择 + 汇总（40 镜·静帧 40·视频 21·完整度 100%）、表格（类型/人物/场景/静帧/视频/音频/变体/状态）、只看缺失、全选、勾选批量栏（重做/选用版本/高优先级/删除 + 版本号 + 预览 + 执行确认）、单镜详情（静帧/视频，媒体路径从绝对路径推导）、整理人工素材、导出素材包 |
| ✅ 审核页已接 | 三块：① 一致性检查（相对/绝对模式 + 阈值 + 开始审核/读上次结果，OK34/WARN0/FAIL6 + 逐镜中位/最差/说明）② 批内聚类离群检测（中位数+MAD，林越/月白各 26 镜、整组质量正常）③ 角色三视图状态 |
| ⏳ 待接 | 记忆/日志/版本/快照/回收站/设置/用户/3D/电台/监控/成片/剧情（多为表格页） |

**验证方式**：构建产物复制到 `src/manju/web/static/vue-legacy/`，同源访问
`/static/vue-legacy/index.html`，与 `/static/legacy/index.html` 逐页截图对比。
首页已对齐（统计 1/1/1/0.0000、ComfyUI 告警、预估 ¥203.20 逐项明细、项目卡片、最近任务）。

## 开发

```bash
cd web-vue-legacy
npm install          # 走 .npmrc 里的 npmmirror
npm run dev          # http://localhost:5180，#/ 首页
npm run build        # 产物 dist-legacy/
```

## 迁移原则

1. **HTML 不重写**：直接沿用 legacy 的 class 与结构，样式表也同一份 —— 保证「换掉后看起来没变」
2. **DOM 查询换成响应式**：`document.querySelector('#homeStats').innerHTML = ...` → `ref` + 模板
3. **接口不变**：路径、参数、返回结构都不动（`api.js` 是同一批端点）
4. **逐页替换，可回退**：一页验证通过再切这一页，旧前端保留到全部迁完

## 已裁掉的页面

- **电台**（#/radio）：2026-12-09 按需求删除（导航项、路由、组件一起删）。旧前端与后端接口暂时保留，等整版切换时一起清。
