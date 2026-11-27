# -*- coding: utf-8 -*-
"""用 HTML+CSS 生成架构图，再用浏览器截图。

思路：
    纯手工控制布局（CSS Grid/Flex），完全可控。
    浏览器渲染 → 截图 → PNG。
"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\deepseek文件区\manju\架构图\画图.html'
os.makedirs(os.path.dirname(OUT), exist_ok=True)

HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    background: #fff;
    padding: 40px;
    width: 1680px;
  }
  .title { font-size:30px; font-weight:700; color:#1a202c; margin-bottom:6px; }
  .subtitle { font-size:13px; color:#718096; margin-bottom:28px; }

  .layer {
    border-radius:14px;
    padding:12px 16px 16px;
    margin-bottom:16px;
    border:2.5px solid;
    position:relative;
  }
  .layer-label {
    font-size:14px; font-weight:700;
    margin-bottom:10px;
    display:flex; align-items:center; gap:8px;
  }
  .layer-label::before {
    content:''; width:4px; height:14px; border-radius:2px;
    background:currentColor;
  }

  .present { background:#e8f5ff; border-color:#4a90d9; color:#2b5f8f; }
  .service { background:#e9f7ec; border-color:#38a169; color:#276749; }
  .core    { background:#fff9e6; border-color:#d69e2e; color:#8a5a00; }
  .plugin  { background:#f7f0ff; border-color:#805ad5; color:#553098; }
  .ext     { background:#f6f6f6; border-color:#adb5bd; color:#495057; }

  .row { display:flex; gap:10px; }
  .row > * { flex:1; }

  .box {
    background:#fff;
    border-radius:8px;
    border:1.5px solid;
    padding:8px 10px;
    text-align:center;
  }
  .box .n { font-size:12.5px; font-weight:700; color:#1a202c; }
  .box .d { font-size:10.5px; color:#718096; margin-top:3px; line-height:1.4; }

  .present .box { border-color:#4a90d9; }
  .service .box { border-color:#38a169; }
  .core .box { border-color:#d69e2e; }
  .plugin .box { border-color:#805ad5; }
  .ext .box { border-color:#adb5bd; }

  /* 中间件链的箭头 */
  .chain { display:flex; align-items:center; gap:0; }
  .chain .box { flex:1; }
  .chain .arrow {
    flex:0 0 26px; text-align:center; color:#38a169;
    font-size:16px; font-weight:700;
  }

  /* 核心层分组 */
  .groups { display:grid; grid-template-columns:repeat(6, 1fr); gap:10px; }
  .group {
    background:#fffdf5; border:1.5px solid #e0b84a;
    border-radius:8px; padding:8px;
  }
  .group .gt {
    font-size:11px; font-weight:700; color:#8a5a00;
    text-align:center; margin-bottom:6px;
    padding-bottom:5px; border-bottom:1px dashed #e0b84a;
  }
  .group .item {
    font-size:10px; color:#2d3748; padding:4px 6px;
    background:#fff; border-radius:5px; margin-bottom:4px;
    border:1px solid #f0e0b0; line-height:1.35;
  }
  .group .item b { display:block; font-size:10.5px; }
  .group .item span { color:#718096; font-size:9.5px; }
  .group .item:last-child { margin-bottom:0; }

  /* 插件层 7 列 */
  .plugins { display:grid; grid-template-columns:repeat(7, 1fr); gap:10px; }
  .plugins .box { text-align:left; }
  .plugins .box .n { text-align:center; margin-bottom:5px; }
  .plugins .box .m {
    font-size:9.5px; color:#4a5568; line-height:1.6;
  }

  .exts { display:grid; grid-template-columns:repeat(6, 1fr); gap:10px; }

  /* 层间箭头 */
  .down {
    text-align:center; color:#a0aec0; font-size:14px;
    margin:-6px 0 6px; line-height:1;
  }
</style>
</head>
<body>

<div class="title">AI 漫剧自动化生产平台 · 总体架构</div>
<div class="subtitle">
  四层架构　·　22 个可替换 AI Provider　·　110 个 API 端点　·　15 个管理页面　·　2.4 万行代码
</div>

<!-- ========== 表现层 ========== -->
<div class="layer present">
  <div class="layer-label">表现层</div>
  <div class="row">
    <div class="box">
      <div class="n">Web 单页应用</div>
      <div class="d">15 个页面 · 原生 JS · 175 KB 单文件</div>
    </div>
    <div class="box">
      <div class="n">CLI</div>
      <div class="d">同一套核心 · PyInstaller 打包</div>
    </div>
    <div class="box">
      <div class="n">REST API</div>
      <div class="d">110 个端点 · JSON</div>
    </div>
  </div>
</div>

<div class="down">▼</div>

<!-- ========== 服务层 ========== -->
<div class="layer service">
  <div class="layer-label">服务层 · 中间件链（顺序不可颠倒）</div>
  <div class="chain">
    <div class="box"><div class="n">限流</div><div class="d">600/min<br>登录 10/min</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">鉴权</div><div class="d">HMAC 签名<br>7天TTL·改密吊销</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">RBAC</div><div class="d">4 角色<br>27 权限点</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">危险确认</div><div class="d">一次性令牌<br>参数哈希绑定</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">路由</div><div class="d">110 端点<br>分发</div></div>
  </div>
</div>

<div class="down">▼</div>

<!-- ========== 核心层 ========== -->
<div class="layer core">
  <div class="layer-label">核心层</div>
  <div class="groups">
    <div class="group">
      <div class="gt">编排与状态</div>
      <div class="item"><b>orchestrator</b><span>七阶段主控</span></div>
      <div class="item"><b>progress</b><span>三层进度 / ETA</span></div>
      <div class="item"><b>runtime</b><span>运行任务注册表</span></div>
    </div>
    <div class="group">
      <div class="gt">持久化</div>
      <div class="item"><b>store</b><span>跨进程同步 / 文件锁</span></div>
      <div class="item"><b>versioning</b><span>版本 / 变体 / 快照</span></div>
      <div class="item"><b>trash</b><span>回收站 / 软删除</span></div>
    </div>
    <div class="group">
      <div class="gt">回滚防护</div>
      <div class="item"><b>rollback_guard</b><span>四重前置校验</span></div>
      <div class="item"><b>rollback_policy</b><span>四种策略 / 等待队列</span></div>
      <div class="item"><b>integrity</b><span>产物完整性校验</span></div>
    </div>
    <div class="group">
      <div class="gt">鉴权校验</div>
      <div class="item"><b>auth</b><span>PBKDF2 · RBAC</span></div>
      <div class="item"><b>danger</b><span>18 类危险操作</span></div>
      <div class="item"><b>validate</b><span>白名单 / 长度 / 保留名</span></div>
    </div>
    <div class="group">
      <div class="gt">成本资源</div>
      <div class="item"><b>spend</b><span>镜头/任务/日 三层记账</span></div>
      <div class="item"><b>gpu</b><span>显存 / 利用率采样</span></div>
      <div class="item"><b>ratelimit</b><span>QPS / 并发 / 日配额</span></div>
    </div>
    <div class="group">
      <div class="gt">质量可观测</div>
      <div class="item"><b>consistency</b><span>跨镜一致性校验</span></div>
      <div class="item"><b>story_state</b><span>剧情状态继承</span></div>
      <div class="item"><b>alerting</b><span>4 级告警 / 去重</span></div>
    </div>
  </div>
</div>

<div class="down">▼</div>

<!-- ========== 插件层 ========== -->
<div class="layer plugin">
  <div class="layer-label">插件层 · 7 类能力 / 22 个实现 · 统一签名 · 注册即用</div>
  <div class="plugins">
    <div class="box">
      <div class="n">写剧本 (10)</div>
      <div class="m">deepseek<br>doubao<br>glm<br>kimi<br>qwen<br>openai<br>ollama<br>siliconflow<br>mock / manual</div>
    </div>
    <div class="box">
      <div class="n">画图 (8)</div>
      <div class="m">comfyui<br>sdwebui<br>sdxl<br>realistic<br>doubao<br>openai_image<br>placeholder<br>manual</div>
    </div>
    <div class="box">
      <div class="n">做视频 (7)</div>
      <div class="m">kling<br>jimeng<br>hailuo<br>vidu<br>blender<br>null<br>manual</div>
    </div>
    <div class="box">
      <div class="n">配音 (4)</div>
      <div class="m">edge<br>volc<br>mock<br>manual</div>
    </div>
    <div class="box">
      <div class="n">配乐 (4)</div>
      <div class="m">synth<br>library<br>none<br>manual</div>
    </div>
    <div class="box">
      <div class="n">剪辑 (5)</div>
      <div class="m">auto_cut<br>rhythm<br>lipsync<br>pack<br>manual</div>
    </div>
    <div class="box">
      <div class="n">日志 (4)</div>
      <div class="m">excel<br>csv<br>jsonl<br>console</div>
    </div>
  </div>
</div>

<div class="down">▼</div>

<!-- ========== 外部依赖 ========== -->
<div class="layer ext">
  <div class="layer-label">外部依赖</div>
  <div class="exts">
    <div class="box"><div class="n">ComfyUI</div><div class="d">本地推理<br>SD1.5 + ControlNet</div></div>
    <div class="box"><div class="n">火山方舟</div><div class="d">Seedream 图像<br>Seedance 视频</div></div>
    <div class="box"><div class="n">可灵 / 即梦</div><div class="d">云端视频生成</div></div>
    <div class="box"><div class="n">edge-tts</div><div class="d">语音合成</div></div>
    <div class="box"><div class="n">ffmpeg</div><div class="d">视频合成 / 字幕</div></div>
    <div class="box"><div class="n">nvidia-smi</div><div class="d">显存 / 利用率采样</div></div>
  </div>
</div>

</body>
</html>
'''

with open(OUT, 'w', encoding='utf-8') as f:
    f.write(HTML)

print("已生成:", OUT)
print("字符数:", len(HTML))
