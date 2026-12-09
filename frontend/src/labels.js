// 中文文案表：所有「配置里出现的英文标识」都在这里翻译一遍。
// 为什么不在页面里直接写中文：设置页的选项是从后端 /api/health 动态拉的，
// 后端只给 id（deepseek/doubao/...），翻译必须按 id 查，所以单独放一张表。

// 各环节的实现（provider）中文名。key 是后端返回的 id。
export const PROVIDER_LABELS = {
  // 剧本
  deepseek: '深度求索 DeepSeek',
  doubao: '豆包（火山方舟）',
  glm: '智谱 GLM',
  kimi: 'Kimi（月之暗面）',
  ollama: '本地 Ollama',
  openai: 'OpenAI',
  qwen: '通义千问',
  siliconflow: '硅基流动',
  siliconflow_vl: '硅基流动（多模态）',
  mock: '假数据（测试用）',
  manual: '手工填写 / 手工放素材',
  // 出图
  comfyui: '本地 ComfyUI',
  openai_image: 'OpenAI 出图',
  placeholder: '占位图（测试用）',
  realistic: '写实风（提示词模板）',
  sdwebui: '本地 SD WebUI',
  sdxl: '本地 SDXL',
  // 出视频
  blender: 'Blender 3D',
  hailuo: '海螺 MiniMax',
  jimeng: '即梦（火山）',
  kling: '可灵（快手）',
  vidu: '生数 Vidu',
  null: '不出视频（用静态图代替）',
  consistency: '一致性检查',
  none: '不配乐',
  // 配音 / 配乐
  ark: '火山方舟 TTS',
  edge: '微软 Edge TTS（免费）',
  volc: '火山语音',
  library: '本地曲库',
  none: '不配乐',
  synth: '程序合成',
  // 剪辑
  auto_cut: '自动剪辑',
  lipsync: '口型同步',
  pack: '只打素材包（不合成）',
  rhythm: '节奏剪辑（跟 BGM 卡点）',
  // 日志
  console: '控制台输出',
  csv: 'CSV 文件',
  excel: 'Excel 文件',
  jsonl: 'JSONL 文件',
  // 其他
  simple: '简单合成',
  local: '本地模型',
}

// 枚举型配置：值 → 中文（含取舍说明）。有这张表的字段渲染成下拉，而不是输入框。
export const ENUM_OPTIONS = {
  OUTPUT_RESOLUTION: [
    { value: '720p', label: '720p（快、省）' },
    { value: '1080p', label: '1080p（默认）' },
    { value: '2k', label: '2K（慢，成本高）' },
    { value: '4k', label: '4K（最慢，成本最高）' },
  ],
  IMAGE_GEN_SIZE: [
    { value: 'draft', label: '草稿（便宜快，先看构图）' },
    { value: 'final', label: '精修（贵，出交付图）' },
  ],
  IMAGE_MODEL: [
    { value: 'sd15', label: 'SD1.5（快，显存小）' },
    { value: 'sdxl', label: 'SDXL（画质好，慢一倍）' },
  ],
  JIMENG_RESOLUTION: [
    { value: '720p', label: '720p（默认）' },
    { value: '1080p', label: '1080p（更清晰，更贵）' },
  ],
}

// 把 provider id 翻成中文；没收录的退回原 id，不至于显示空白
export function providerLabel(id) {
  return PROVIDER_LABELS[id] || id
}


// 流水线阶段 id → 中文。后端各种返回里都是 script/image/video 这种 id，
// 页面表格直接显示英文观感很差，统一在这里翻译。
export const STAGE_CN = {
  script: '剧本',
  image: '出图',
  video: '视频',
  audio: '配音',
  tts: '配音',
  bgm: '配乐',
  edit: '剪辑',
  report: '报表',
  scene3d: '3D 场景',
  radio: '电台',
}

export function stageLabel(id) {
  return STAGE_CN[id] || id || '—'
}

// 任务/事件状态 → 中文。日志、巡检、队列等页面的状态列都走这里。
export const STATUS_CN = {
  ok: '成功',
  degraded: '降级',
  failed: '失败',
  skipped: '跳过',
  done: '已完成',
  running: '进行中',
  queued: '排队中',
  cancelled: '已取消',
  stale: '已中断',
  pending: '等待人工',
}

export function statusLabel(id) {
  return STATUS_CN[id] || id || '—'
}