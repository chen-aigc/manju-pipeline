# -*- coding: utf-8 -*-
"""生成三张独立 HTML 架构图（可直接浏览器打开截图）。

输出：
    01_总体架构.html
    02_流水线数据流.html
    03_安全与可回溯.html
"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

OUT_DIR = r'D:\deepseek文件区\manju\架构图'
os.makedirs(OUT_DIR, exist_ok=True)

# ---------- 公共 CSS ----------
BASE_CSS = r'''
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    background: #fff;
    padding: 48px;
    width: 1720px;
    -webkit-font-smoothing: antialiased;
  }
  .title { font-size:32px; font-weight:700; color:#1a202c; margin-bottom:8px; }
  .subtitle { font-size:14px; color:#718096; margin-bottom:32px; }

  .layer {
    border-radius:14px;
    padding:14px 18px 18px;
    margin-bottom:14px;
    border:2.5px solid;
    position:relative;
  }
  .layer-label {
    font-size:15px; font-weight:700;
    margin-bottom:12px;
    display:flex; align-items:center; gap:9px;
  }
  .layer-label::before {
    content:''; width:4px; height:16px; border-radius:2px;
    background:currentColor;
  }
  .present { background:#e8f5ff; border-color:#4a90d9; color:#2b5f8f; }
  .service { background:#e9f7ec; border-color:#38a169; color:#276749; }
  .core    { background:#fff9e6; border-color:#d69e2e; color:#8a5a00; }
  .plugin  { background:#f7f0ff; border-color:#805ad5; color:#553098; }
  .ext     { background:#f6f6f6; border-color:#adb5bd; color:#495057; }
  .danger  { background:#fff5f5; border-color:#c53030; color:#9b2c2c; }

  .row { display:flex; gap:12px; }
  .row > * { flex:1; }

  .box {
    background:#fff;
    border-radius:9px;
    border:1.5px solid;
    padding:10px 12px;
    text-align:center;
  }
  .box .n { font-size:13px; font-weight:700; color:#1a202c; }
  .box .d { font-size:11px; color:#718096; margin-top:4px; line-height:1.5; }

  .present .box { border-color:#4a90d9; }
  .service .box { border-color:#38a169; }
  .core .box { border-color:#d69e2e; }
  .plugin .box { border-color:#805ad5; }
  .ext .box { border-color:#adb5bd; }
  .danger .box { border-color:#c53030; }

  .chain { display:flex; align-items:center; }
  .chain .box { flex:1; }
  .chain .arrow {
    flex:0 0 30px; text-align:center; color:#38a169;
    font-size:18px; font-weight:700;
  }

  .groups { display:grid; grid-template-columns:repeat(6, 1fr); gap:12px; }
  .group {
    background:#fffdf5; border:1.5px solid #e0b84a;
    border-radius:9px; padding:9px;
  }
  .group .gt {
    font-size:12px; font-weight:700; color:#8a5a00;
    text-align:center; margin-bottom:7px;
    padding-bottom:6px; border-bottom:1px dashed #e0b84a;
  }
  .group .item {
    font-size:10.5px; color:#2d3748; padding:5px 7px;
    background:#fff; border-radius:6px; margin-bottom:5px;
    border:1px solid #f0e0b0; line-height:1.4;
  }
  .group .item b { display:block; font-size:11px; }
  .group .item span { color:#718096; font-size:10px; }
  .group .item:last-child { margin-bottom:0; }

  .plugins { display:grid; grid-template-columns:repeat(7, 1fr); gap:12px; }
  .plugins .box { text-align:left; padding:10px; }
  .plugins .box .n {
    text-align:center; margin-bottom:7px;
    padding-bottom:6px; border-bottom:1px solid #e9d8ff;
  }
  .plugins .box .m { font-size:10.5px; color:#4a5568; line-height:1.75; }

  .exts { display:grid; grid-template-columns:repeat(6, 1fr); gap:12px; }

  .down {
    text-align:center; color:#cbd5e0; font-size:16px;
    margin:-4px 0 8px; line-height:1;
  }
'''


def write_html(name, body):
    html = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>%s</title>
<style>%s</style>
</head>
<body>
%s
</body>
</html>
''' % (name, BASE_CSS, body)
    path = os.path.join(OUT_DIR, name + '.html')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(html)
    print("  ✅ %s.html  %d 字符" % (name, len(html)))
    return path


# ================================================================
# 图 1：总体架构
# ================================================================
def build_overview():
    return '''
<div class="title">AI 漫剧自动化生产平台 · 总体架构</div>
<div class="subtitle">
  四层架构　·　22 个可替换 AI Provider　·　110 个 API 端点　·　15 个管理页面　·　2.4 万行代码
</div>

<div class="layer present">
  <div class="layer-label">表现层</div>
  <div class="row">
    <div class="box"><div class="n">Web 单页应用</div>
      <div class="d">15 个页面 · 原生 JS · 175 KB 单文件</div></div>
    <div class="box"><div class="n">CLI</div>
      <div class="d">同一套核心 · PyInstaller 打包</div></div>
    <div class="box"><div class="n">REST API</div>
      <div class="d">110 个端点 · JSON</div></div>
  </div>
</div>

<div class="down">▼</div>

<div class="layer service">
  <div class="layer-label">服务层 · 中间件链（顺序不可颠倒）</div>
  <div class="chain">
    <div class="box"><div class="n">限流</div><div class="d">600/min<br>登录 10/min</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">鉴权</div><div class="d">HMAC 签名<br>7天TTL · 改密吊销</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">RBAC</div><div class="d">4 角色<br>27 权限点</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">危险确认</div><div class="d">一次性令牌<br>参数哈希绑定</div></div>
    <div class="arrow">→</div>
    <div class="box"><div class="n">路由</div><div class="d">110 端点<br>分发</div></div>
  </div>
</div>

<div class="down">▼</div>

<div class="layer core">
  <div class="layer-label">核心层</div>
  <div class="groups">
    <div class="group"><div class="gt">编排与状态</div>
      <div class="item"><b>orchestrator</b><span>七阶段主控</span></div>
      <div class="item"><b>progress</b><span>三层进度 / ETA</span></div>
      <div class="item"><b>runtime</b><span>运行任务注册表</span></div>
    </div>
    <div class="group"><div class="gt">持久化</div>
      <div class="item"><b>store</b><span>跨进程同步 / 文件锁</span></div>
      <div class="item"><b>versioning</b><span>版本 / 变体 / 快照</span></div>
      <div class="item"><b>trash</b><span>回收站 / 软删除</span></div>
    </div>
    <div class="group"><div class="gt">回滚防护</div>
      <div class="item"><b>rollback_guard</b><span>四重前置校验</span></div>
      <div class="item"><b>rollback_policy</b><span>四策略 / 等待队列</span></div>
      <div class="item"><b>integrity</b><span>产物完整性校验</span></div>
    </div>
    <div class="group"><div class="gt">鉴权校验</div>
      <div class="item"><b>auth</b><span>PBKDF2 · RBAC</span></div>
      <div class="item"><b>danger</b><span>18 类危险操作</span></div>
      <div class="item"><b>validate</b><span>白名单 / 长度 / 保留名</span></div>
    </div>
    <div class="group"><div class="gt">成本资源</div>
      <div class="item"><b>spend</b><span>三层记账</span></div>
      <div class="item"><b>gpu</b><span>显存 / 利用率采样</span></div>
      <div class="item"><b>ratelimit</b><span>QPS / 并发 / 日配额</span></div>
    </div>
    <div class="group"><div class="gt">质量可观测</div>
      <div class="item"><b>consistency</b><span>跨镜一致性校验</span></div>
      <div class="item"><b>story_state</b><span>剧情状态继承</span></div>
      <div class="item"><b>alerting</b><span>4 级告警 / 去重</span></div>
    </div>
  </div>
</div>

<div class="down">▼</div>

<div class="layer plugin">
  <div class="layer-label">插件层 · 7 类能力 / 22 个实现 · 统一签名 · 注册即用</div>
  <div class="plugins">
    <div class="box"><div class="n">写剧本 (10)</div><div class="m">
      deepseek<br>doubao<br>glm<br>kimi<br>qwen<br>openai<br>ollama<br>siliconflow<br>mock / manual</div></div>
    <div class="box"><div class="n">画图 (8)</div><div class="m">
      comfyui<br>sdwebui<br>sdxl<br>realistic<br>doubao<br>openai_image<br>placeholder<br>manual</div></div>
    <div class="box"><div class="n">做视频 (7)</div><div class="m">
      kling<br>jimeng<br>hailuo<br>vidu<br>blender<br>null<br>manual</div></div>
    <div class="box"><div class="n">配音 (4)</div><div class="m">
      edge<br>volc<br>mock<br>manual</div></div>
    <div class="box"><div class="n">配乐 (4)</div><div class="m">
      synth<br>library<br>none<br>manual</div></div>
    <div class="box"><div class="n">剪辑 (5)</div><div class="m">
      auto_cut<br>rhythm<br>lipsync<br>pack<br>manual</div></div>
    <div class="box"><div class="n">日志 (4)</div><div class="m">
      excel<br>csv<br>jsonl<br>console</div></div>
  </div>
</div>

<div class="down">▼</div>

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
'''


# ================================================================
# 图 2：流水线数据流
# ================================================================
PIPE_CSS = r'''
  .stages { display:grid; grid-template-columns:repeat(7, 1fr); gap:14px; }
  .stage {
    background:#fff; border-radius:10px; border:2px solid;
    overflow:hidden; display:flex; flex-direction:column;
  }
  .stage .hd {
    padding:9px; text-align:center; color:#fff;
  }
  .stage .hd .t { font-size:14px; font-weight:700; }
  .stage .hd .s { font-size:10px; opacity:.85; margin-top:2px; }
  .stage .bd { padding:9px; flex:1; }
  .stage .bd .it {
    background:#fafafa; border-radius:6px; border:1px solid #e2e8f0;
    padding:6px 7px; margin-bottom:6px; font-size:10.5px; line-height:1.45;
  }
  .stage .bd .it:last-child { margin-bottom:0; }
  .stage .bd .it .lb { color:#718096; font-size:9.5px; }
  .stage .bd .it .vl { color:#1a202c; font-weight:600; }

  .s-green { border-color:#38a169; }
  .s-green .hd { background:#38a169; }
  .s-yellow { border-color:#d69e2e; }
  .s-yellow .hd { background:#d69e2e; }

  .artifacts { display:flex; align-items:center; gap:14px; }
  .art {
    flex:1; background:#fff; border-radius:9px; border:2px solid;
    padding:12px; text-align:center;
  }
  .art .nm { font-size:13px; font-weight:700; color:#1a202c; }
  .art .lb { font-size:11px; margin-top:4px; }
  .art .ar { font-size:18px; color:#cbd5e0; font-weight:700; }

  .notes { background:#f8f9fa; border:2px solid #e2e8f0; border-radius:12px;
           padding:18px 22px; }
  .notes .t { font-size:15px; font-weight:700; color:#2d3748; margin-bottom:12px; }
  .notes .nrow { display:flex; gap:14px; margin-bottom:9px; font-size:12px; }
  .notes .nrow:last-child { margin-bottom:0; }
  .notes .nk { flex:0 0 110px; font-weight:700; color:#d69e2e; }
  .notes .nv { flex:1; color:#4a5568; line-height:1.5; }
'''


def build_pipeline():
    stages = [
        ('①', '剧本', 'script · 大模型写分镜', 'green', [
            ('输入', '一句话或一段题材'),
            ('输出', 'script.json'),
            ('字段', '镜头/场景/人物/对白'),
            ('约束', 'JSON Schema 校验'),
        ]),
        ('②', '出图', 'image · 文生图', 'green', [
            ('输入', 'image_prompt'),
            ('输出', 'shot_XX.png'),
            ('校验', '可解码 / 尺寸 / 体积'),
            ('变体', '多版本可选可切换'),
        ]),
        ('③', '视频', 'video · 图生视频', 'green', [
            ('输入', '静帧 + prompt'),
            ('输出', 'shot_XX.mp4'),
            ('降级', '失败转静态图'),
            ('参数', '时长 / 首尾帧'),
        ]),
        ('④', '配音', 'tts · 语音合成', 'green', [
            ('输入', '对白文本'),
            ('输出', 'sXX_XX.mp3'),
            ('合并', 'shot_XX.mp3'),
            ('产出', '字幕时间轴'),
        ]),
        ('⑤', '配乐', 'bgm · 背景音乐', 'green', [
            ('输入', '镜头情绪'),
            ('输出', 'bgm_track.mp3'),
            ('兜底', '无音乐也能出片'),
            ('可选', '本地曲库'),
        ]),
        ('⑥', '剪辑', 'edit · 视频合成', 'green', [
            ('输入', '图/视频 + 音频 + 字幕'),
            ('输出', 'chapter_XXX.mp4'),
            ('处理', '拼接 / 字幕 / 转场'),
            ('优化', '硬链接省空间'),
        ]),
        ('⑦', '报表', 'report · 交付物', 'yellow', [
            ('输出', 'report.xlsx'),
            ('输出', 'cost.json'),
            ('输出', '一致性报告'),
            ('输出', '人工待办清单'),
        ]),
    ]

    parts = []
    parts.append('<div class="title">流水线 · 七阶段数据流</div>')
    parts.append('<div class="subtitle">从一句话到成片　·　每阶段完成即原子落盘　·　'
                 '失败降级进人工待办队列　·　支持断点续跑</div>')
    parts.append('<div class="stages">')

    for num, name, sub, color, items in stages:
        parts.append('<div class="stage s-%s">' % color)
        parts.append('<div class="hd"><div class="t">%s %s</div>'
                     '<div class="s">%s</div></div>' % (num, name, sub))
        parts.append('<div class="bd">')
        for lb, vl in items:
            parts.append('<div class="it"><span class="lb">%s</span><br>'
                         '<span class="vl">%s</span></div>' % (lb, vl))
        parts.append('</div></div>')

    parts.append('</div>')
    parts.append('<div class="down" style="margin:18px 0">▼</div>')

    # 产物链
    parts.append('<div class="layer" style="background:#f7fafc;border-color:#cbd5e0">')
    parts.append('<div class="layer-label" style="color:#4a5568">产物链</div>')
    parts.append('<div class="artifacts">')

    arts = [
        ('script.json', '剧本', '#38a169'),
        ('images/*.png', '静帧', '#38a169'),
        ('videos/*.mp4', '视频片段', '#38a169'),
        ('audio/*.mp3', '配音 + 字幕', '#38a169'),
        ('chapter.mp4', '成片', '#d69e2e'),
        ('manual_todo/', '人工待办', '#c53030'),
    ]
    for i, (nm, lb, col) in enumerate(arts):
        parts.append('<div class="art" style="border-color:%s">'
                     '<div class="nm">%s</div>'
                     '<div class="lb" style="color:%s">%s</div></div>'
                     % (col, nm, col, lb))
        if i < len(arts) - 1:
            parts.append('<div class="ar">→</div>')

    parts.append('</div></div>')
    parts.append('<div style="height:16px"></div>')

    # 状态说明
    parts.append('<div class="notes">')
    parts.append('<div class="t">状态与重入机制</div>')
    for k, v in [
        ('断点续跑', '每阶段完成即写入 state.json，中断后重跑自动跳过已完成项，'
                     '不需要从头再来'),
        ('完整性校验', '每个产物落盘后校验可解码性 / 尺寸 / 体积；'
                       '不合格写入人工待办队列，而不是直接抛错中断整条流水线'),
        ('失败降级', '视频生成失败自动降级为静态图 + 转场，保证流水线不卡死；'
                     '降级项单独标记，事后可补做'),
        ('成本记账', '每次插件调用记录金额与耗时，按镜头 / 任务 / 日三层汇总，'
                     '超阈值触发告警'),
    ]:
        parts.append('<div class="nrow"><div class="nk">%s</div>'
                     '<div class="nv">%s</div></div>' % (k, v))
    parts.append('</div>')

    return '\n'.join(parts)


# ================================================================
# 图 3：安全与可回溯
# ================================================================
SEC_CSS = r'''
  .gates { display:flex; align-items:center; gap:0; }
  .gates .box { flex:1; }
  .gates .arrow { flex:0 0 34px; text-align:center; color:#38a169;
                  font-size:20px; font-weight:700; }

  .two { display:grid; grid-template-columns:1fr 1fr; gap:14px; }

  .steps .st {
    display:flex; gap:10px; align-items:flex-start;
    padding:7px 0; border-bottom:1px dashed #fed7d7;
  }
  .steps .st:last-child { border-bottom:none; }
  .steps .num {
    flex:0 0 24px; height:24px; border-radius:12px;
    background:#c53030; color:#fff; font-size:11px; font-weight:700;
    display:flex; align-items:center; justify-content:center;
  }
  .steps .tx { flex:1; }
  .steps .tx .h { font-size:12px; font-weight:700; color:#1a202c; }
  .steps .tx .b { font-size:10.5px; color:#718096; margin-top:2px;
                  line-height:1.4; }

  .checks .ck {
    display:flex; gap:10px; padding:6px 0; font-size:11.5px;
    border-bottom:1px dotted #f0e0b0;
  }
  .checks .ck:last-child { border-bottom:none; }
  .checks .ck .k { flex:0 0 110px; font-weight:700; color:#8a5a00; }
  .checks .ck .v { flex:1; color:#4a5568; }

  .policies { display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; }
  .policy { background:#fff; border-radius:9px; border:2px solid;
            overflow:hidden; }
  .policy .hd { padding:8px; text-align:center; color:#fff;
                font-size:13px; font-weight:700; }
  .policy .bd { padding:9px; font-size:10.5px; color:#4a5568;
                line-height:1.5; text-align:center; }
  .policy .rk { font-size:10.5px; margin-top:6px; font-weight:700; }

  .versions { display:grid; grid-template-columns:repeat(3, 1fr); gap:12px; }

  .bugbox { background:#fff5f5; border:2px solid #c53030; border-radius:12px;
            padding:16px 20px; }
  .bugbox .t { font-size:14px; font-weight:700; color:#c53030;
               margin-bottom:10px; }
  .bugbox .l { font-size:11.5px; color:#4a5568; line-height:1.7;
               margin-bottom:4px; }
  .bugbox .l b { color:#2d3748; }
'''


def build_security():
    p = []
    p.append('<div class="title">安全边界与可回溯设计</div>')
    p.append('<div class="subtitle">五道关卡　·　18 类危险操作　·　'
             '四种回滚策略　·　全部可撤销</div>')

    # ① 五道关卡
    p.append('<div class="layer service">')
    p.append('<div class="layer-label">① 请求进入：五道关卡（顺序不可颠倒）</div>')
    p.append('<div class="gates">')
    gates = [
        ('限流', '滑动窗口<br>普通 600/min<br>登录 10/min<br>健康 600/min'),
        ('鉴权', 'HMAC-SHA256<br>7 天 TTL<br>改密即吊销<br>登出即失效'),
        ('RBAC', '4 角色 × 27 权限点<br>admin 27 / op 23<br>viewer 12 / guest 1<br>路径→权限映射'),
        ('输入校验', '白名单字符<br>长度上限 64<br>拒绝保留名<br>拒绝类型混淆'),
        ('危险确认', '一次性令牌<br>参数哈希绑定<br>5 分钟过期<br>篡改即拒绝'),
    ]
    for i, (nm, desc) in enumerate(gates):
        p.append('<div class="box"><div class="n">%s</div>'
                 '<div class="d">%s</div></div>' % (nm, desc))
        if i < len(gates) - 1:
            p.append('<div class="arrow">→</div>')
    p.append('</div></div>')

    # 缺陷说明
    p.append('<div class="bugbox">')
    p.append('<div class="t">曾经的真实缺陷（已修复并验证）</div>')
    for lb, tx in [
        ('症状', '任意角色（viewer / operator）可调用 /api/auth/enabled 关闭鉴权，'
                 '进而使整个权限体系失效'),
        ('根因', '鉴权中间件用 <b>path.startswith("/api/auth/")</b> 做白名单，'
                 '把需要权限检查的 /api/auth/enabled 也一并放过了'),
        ('修复', '白名单改为<b>精确匹配</b>，只放行 /api/auth/status 与 '
                 '/api/auth/login；其余一律走完整鉴权链'),
        ('验证', '安全测试 20 项全部通过：路径穿越 / 越权 / 令牌伪造 / '
                 '危险操作绕过 / 命令注入 / 信息泄露 / 资源耗尽'),
    ]:
        p.append('<div class="l"><b>%s：</b>%s</div>' % (lb, tx))
    p.append('</div><div style="height:16px"></div>')

    # ② 删除流程 + ③ 回滚校验
    p.append('<div class="two">')

    # 删除流程
    p.append('<div class="layer danger">')
    p.append('<div class="layer-label">② 破坏性操作：删除流程</div>')
    p.append('<div class="steps">')
    for n, h, b in [
        ('1', '前端二次确认', '显示影响范围与预览，不是一句"确定吗"'),
        ('2', '申请确认令牌', '参数哈希绑定 · 一次性 · 5 分钟 TTL'),
        ('3', '后端校验', '令牌 + 参数比对，任何参数被篡改立即拒绝'),
        ('4', '移入回收站', '保留 7 天，可按条目还原到原位置'),
        ('5', '飞书通知', '操作类型 / 发起人 / 影响范围'),
    ]:
        p.append('<div class="st"><div class="num">%s</div>'
                 '<div class="tx"><div class="h">%s</div>'
                 '<div class="b">%s</div></div></div>' % (n, h, b))
    p.append('</div></div>')

    # 回滚校验
    p.append('<div class="layer core">')
    p.append('<div class="layer-label">③ 回滚前置校验（六重判断）</div>')
    p.append('<div class="checks">')
    for k, v in [
        ('① 版本存在性', '目标版本记录存在且文件在位'),
        ('② 文件完整性', '可解码 / 尺寸 / 体积校验'),
        ('③ 任务运行态', '有任务在跑 → 按策略处理（四种）'),
        ('④ 内容一致性', '与当前完全相同则跳过，避免无意义覆盖'),
        ('⑤ 差异统计', '会改几个镜头，展示给用户确认'),
        ('⑥ 磁盘空间', '不足以备份则警告'),
    ]:
        p.append('<div class="ck"><div class="k">%s</div>'
                 '<div class="v">%s</div></div>' % (k, v))
    p.append('</div></div>')
    p.append('</div>')

    p.append('<div style="height:16px"></div>')

    # ④ 四种策略
    p.append('<div class="layer core">')
    p.append('<div class="layer-label">④ 任务运行中：四种回滚策略</div>')
    p.append('<div class="policies">')
    for nm, desc, risk, col in [
        ('block 阻断', '直接拒绝<br>等用户处理', '无风险', '#38a169'),
        ('wait 等待', '排队<br>任务完成后自动执行', '低', '#4a90d9'),
        ('cancel 取消', '先取消运行中任务<br>再回滚', '中（丢进度）', '#d69e2e'),
        ('force 强制', '不等任务<br>直接回滚', '高（数据不一致）', '#c53030'),
    ]:
        p.append('<div class="policy" style="border-color:%s">'
                 '<div class="hd" style="background:%s">%s</div>'
                 '<div class="bd">%s'
                 '<div class="rk" style="color:%s">风险：%s</div>'
                 '</div></div>' % (col, col, nm, desc, col, risk))
    p.append('</div></div>')

    p.append('<div style="height:16px"></div>')

    # ⑤ 版本体系
    p.append('<div class="layer plugin">')
    p.append('<div class="layer-label">⑤ 三层版本体系</div>')
    p.append('<div class="versions">')
    for nm, path, desc in [
        ('剧本版本', 'chapter_XXX/history/script/',
         '每次改剧本自动归档，可回滚到任一历史版本，支持版本间 diff'),
        ('镜头变体', 'images/variants/shot_XXX/',
         '同一镜头多版本共存，可对比、切换、还原；记录种子与生成参数'),
        ('项目快照', 'project/snapshots/时间戳_名称/',
         '整个项目状态的存档点，可全量还原（还原前先校验覆盖影响）'),
    ]:
        p.append('<div class="box" style="border-color:#805ad5">'
                 '<div class="n">%s</div>'
                 '<div class="d" style="color:#805ad5;margin-top:6px">%s</div>'
                 '<div class="d" style="margin-top:8px">%s</div></div>'
                 % (nm, path, desc))
    p.append('</div></div>')

    return '\n'.join(p)


if __name__ == '__main__':
    print("生成 HTML 架构图...")
    print()

    # 图 1 用公共 CSS
    write_html('01_总体架构', build_overview())

    # 图 2、3 需要额外 CSS
    base_css_orig = BASE_CSS

    # 临时替换 CSS
    import builtins
    def write_with_extra(name, body, extra_css):
        html = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>%s</title>
<style>%s
%s</style>
</head>
<body>
%s
</body>
</html>
''' % (name, base_css_orig, extra_css, body)
        path = os.path.join(OUT_DIR, name + '.html')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(html)
        print("  ✅ %s.html  %d 字符" % (name, len(html)))

    write_with_extra('02_流水线数据流', build_pipeline(), PIPE_CSS)
    write_with_extra('03_安全与可回溯', build_security(), SEC_CSS)

    print()
    print("=" * 70)
    print("输出目录:", OUT_DIR)
    print()
    print("用法：")
    print("  1. 双击打开 .html 文件（用 Chrome / Edge）")
    print("  2. Ctrl+P → 目标选「另存为 PDF」，或")
    print("  3. 用截图工具截取整个页面")
    print()
    print("文件列表:")
    for f in sorted(os.listdir(OUT_DIR)):
        if f.endswith('.html'):
            p = os.path.join(OUT_DIR, f)
            print("  %-32s %7.1f KB" % (f, os.path.getsize(p) / 1024))
