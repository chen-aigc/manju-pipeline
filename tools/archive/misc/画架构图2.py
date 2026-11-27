# -*- coding: utf-8 -*-
"""用 graphviz 绘制三张架构图（PNG + SVG）。"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

# 让 python graphviz 找到 dot
DOT_BIN = r'C:\Program Files\Graphviz\bin'
os.environ['PATH'] = DOT_BIN + os.pathsep + os.environ.get('PATH', '')

from graphviz import Digraph

OUT_DIR = r'D:\deepseek文件区\manju\架构图'
os.makedirs(OUT_DIR, exist_ok=True)

# ---------- 通用样式 ----------
FONT = 'Microsoft YaHei'
FONT_FALLBACK = 'Microsoft YaHei, SimHei, sans-serif'


def save(g, name):
    """输出 PNG 和 SVG。"""
    base = os.path.join(OUT_DIR, name)
    try:
        g.format = 'png'
        g.render(base, cleanup=True)
        print("  ✅ %s.png" % name)
    except Exception as e:
        print("  ❌ %s.png: %s" % (name, e))
    try:
        g.format = 'svg'
        g.render(base, cleanup=True)
        print("  ✅ %s.svg" % name)
    except Exception as e:
        print("  ❌ %s.svg: %s" % (name, e))


# ================================================================
# 图 1：总体架构
# ================================================================
def draw_overview():
    g = Digraph('overview', format='png')
    g.attr(rankdir='TB', splines='ortho', nodesep='0.25', ranksep='0.45',
           fontname=FONT, bgcolor='white', dpi='150',
           pad='0.4', margin='0.2')
    g.attr('node', shape='box', style='rounded,filled',
           fontname=FONT, fontsize='11', penwidth='1.2')
    g.attr('edge', fontname=FONT, fontsize='9', color='#6c757d',
           penwidth='1.5', arrowsize='0.7')

    # 标题
    g.attr('graph', label=(
        '<<B><FONT POINT-SIZE="22">AI 漫剧自动化生产平台 · 总体架构</FONT></B>'
        '<BR/><FONT POINT-SIZE="11" COLOR="#6c757d">'
        '四层架构  ·  22 个可替换 AI Provider  ·  110 个 API 端点  ·  15 个管理页面'
        '</FONT>>'),
        labelloc='t', labeljust='c')

    # ---------- 表现层 ----------
    with g.subgraph(name='cluster_present') as c:
        c.attr(label='表现层', style='rounded,filled', fillcolor='#e8f5ff',
               color='#4a90d9', fontsize='13', fontcolor='#2b5f8f',
               penwidth='2', fontname=FONT)
        c.node('web', 'Web 单页应用\n15 页面 / 原生 JS',
               fillcolor='white', color='#4a90d9')
        c.node('cli', 'CLI\n同一套核心 / PyInstaller',
               fillcolor='white', color='#4a90d9')
        c.node('api', 'REST API\n110 个端点 / JSON',
               fillcolor='white', color='#4a90d9')

    # ---------- 服务层 ----------
    with g.subgraph(name='cluster_service') as c:
        c.attr(label='服务层 · 中间件链（顺序不可颠倒）',
               style='rounded,filled', fillcolor='#e9f7ec',
               color='#38a169', fontsize='13', fontcolor='#276749',
               penwidth='2', fontname=FONT)
        c.node('mw1', '限流\n600/min · 登录 10/min',
               fillcolor='white', color='#38a169')
        c.node('mw2', '鉴权\nHMAC · 7天TTL · 改密吊销',
               fillcolor='white', color='#38a169')
        c.node('mw3', 'RBAC\n4 角色 · 27 权限点',
               fillcolor='white', color='#38a169')
        c.node('mw4', '危险确认\n一次性令牌 · 参数哈希',
               fillcolor='white', color='#38a169')
        c.node('mw5', '路由\n110 端点分发',
               fillcolor='white', color='#38a169')
        c.edge('mw1', 'mw2')
        c.edge('mw2', 'mw3')
        c.edge('mw3', 'mw4')
        c.edge('mw4', 'mw5')

    # ---------- 核心层 ----------
    with g.subgraph(name='cluster_core') as c:
        c.attr(label='核心层', style='rounded,filled', fillcolor='#fff9e6',
               color='#d69e2e', fontsize='13', fontcolor='#8a5a00',
               penwidth='2', fontname=FONT)

        # 编排
        with c.subgraph(name='cluster_orch') as c2:
            c2.attr(label='编排与状态', style='rounded,filled',
                    fillcolor='#fffdf5', color='#e0b84a', fontname=FONT,
                    fontsize='11')
            c2.node('orch', 'orchestrator\n七阶段主控', fillcolor='white',
                    color='#d69e2e')
            c2.node('prog', 'progress\n三层进度', fillcolor='white',
                    color='#d69e2e')
            c2.node('rt', 'runtime\n运行注册表', fillcolor='white',
                    color='#d69e2e')

        # 持久化
        with c.subgraph(name='cluster_persist') as c3:
            c3.attr(label='持久化', style='rounded,filled',
                    fillcolor='#fffdf5', color='#e0b84a', fontname=FONT,
                    fontsize='11')
            c3.node('store', 'store\n跨进程同步', fillcolor='white',
                    color='#d69e2e')
            c3.node('ver', 'versioning\n版本/变体', fillcolor='white',
                    color='#d69e2e')
            c3.node('trash', 'trash\n回收站', fillcolor='white',
                    color='#d69e2e')

        # 回滚
        with c.subgraph(name='cluster_rb') as c4:
            c4.attr(label='回滚防护', style='rounded,filled',
                    fillcolor='#fffdf5', color='#e0b84a', fontname=FONT,
                    fontsize='11')
            c4.node('guard', 'rollback_guard\n前置四重校验',
                    fillcolor='white', color='#d69e2e')
            c4.node('pol', 'rollback_policy\n四种策略',
                    fillcolor='white', color='#d69e2e')

        # 安全
        with c.subgraph(name='cluster_sec') as c5:
            c5.attr(label='鉴权与校验', style='rounded,filled',
                    fillcolor='#fffdf5', color='#e0b84a', fontname=FONT,
                    fontsize='11')
            c5.node('auth', 'auth\nPBKDF2 · RBAC', fillcolor='white',
                    color='#d69e2e')
            c5.node('danger', 'danger\n18 类危险操作', fillcolor='white',
                    color='#d69e2e')
            c5.node('valid', 'validate\n白名单校验', fillcolor='white',
                    color='#d69e2e')

        # 成本
        with c.subgraph(name='cluster_cost') as c6:
            c6.attr(label='成本与资源', style='rounded,filled',
                    fillcolor='#fffdf5', color='#e0b84a', fontname=FONT,
                    fontsize='11')
            c6.node('spend', 'spend\n三层记账', fillcolor='white',
                    color='#d69e2e')
            c6.node('gpu', 'gpu\n显存监控', fillcolor='white',
                    color='#d69e2e')
            c6.node('res', 'resources\n扫描/清理', fillcolor='white',
                    color='#d69e2e')
            c6.node('rl', 'ratelimit\n三层限流', fillcolor='white',
                    color='#d69e2e')

        # 质量
        with c.subgraph(name='cluster_qa') as c7:
            c7.attr(label='质量与可观测', style='rounded,filled',
                    fillcolor='#fffdf5', color='#e0b84a', fontname=FONT,
                    fontsize='11')
            c7.node('cons', 'consistency\n一致性校验',
                    fillcolor='white', color='#d69e2e')
            c7.node('ss', 'story_state\n剧情传递', fillcolor='white',
                    color='#d69e2e')
            c7.node('alert', 'alerting\n告警系统', fillcolor='white',
                    color='#d69e2e')
            c7.node('assets', 'assets_mgr\n素材/批量', fillcolor='white',
                    color='#d69e2e')

    # ---------- 插件层 ----------
    with g.subgraph(name='cluster_plugin') as c:
        c.attr(label='插件层 · 7 类能力 / 22 个实现 · 统一签名',
               style='rounded,filled', fillcolor='#f7f0ff',
               color='#805ad5', fontsize='13', fontcolor='#553098',
               penwidth='2', fontname=FONT)

        plugins = [
            ('p_script', '写剧本 (10)', 'deepseek · doubao · glm\nkimi · qwen · openai\nollama · siliconflow\nmock · manual'),
            ('p_image', '画图 (8)', 'comfyui · sdwebui · sdxl\nrealistic · doubao\nopenai_image\nplaceholder · manual'),
            ('p_video', '做视频 (7)', 'kling · jimeng · hailuo\nvidu · blender\nnull · manual'),
            ('p_tts', '配音 (4)', 'edge · volc\nmock · manual'),
            ('p_bgm', '配乐 (4)', 'synth · library\nnone · manual'),
            ('p_edit', '剪辑 (5)', 'auto_cut · rhythm\nlipsync · pack · manual'),
            ('p_log', '日志 (4)', 'excel · csv\njsonl · console'),
        ]
        for pid, label, members in plugins:
            c.node(pid, '%s\n\n%s' % (label, members),
                   fillcolor='white', color='#805ad5', fontsize='9')

    # ---------- 外部依赖 ----------
    with g.subgraph(name='cluster_ext') as c:
        c.attr(label='外部依赖', style='rounded,filled',
               fillcolor='#f6f6f6', color='#adb5bd', fontsize='13',
               fontcolor='#495057', penwidth='2', fontname=FONT)
        c.node('layers', '', style='invis', width='0.01', height='0.01')
        c.node('e1', 'ComfyUI\n本地推理', fillcolor='white',
               color='#adb5bd', fontsize='10')
        c.node('e2', '火山方舟\nSeedream/Seedance', fillcolor='white',
               color='#adb5bd', fontsize='10')
        c.node('e3', '可灵 / 即梦\n云端视频', fillcolor='white',
               color='#adb5bd', fontsize='10')
        c.node('e4', 'edge-tts\n语音合成', fillcolor='white',
               color='#adb5bd', fontsize='10')
        c.node('e5', 'ffmpeg\n视频合成', fillcolor='white',
               color='#adb5bd', fontsize='10')
        c.node('e6', 'nvidia-smi\n显存采样', fillcolor='white',
               color='#adb5bd', fontsize='10')
        c.edge('e1', 'e2', style='invis')
        c.edge('e2', 'e3', style='invis')
        c.edge('e3', 'e4', style='invis')
        c.edge('e4', 'e5', style='invis')
        c.edge('e5', 'e6', style='invis')
        # 删掉占位节点
        c.attr('node', shape='point', style='invis')
        c.node('layers', '')

    # ---------- 层间连接 ----------
    g.edge('web', 'mw1', label='HTTP', style='bold', color='#4a90d9')
    g.edge('cli', 'mw1', label='直接调用', color='#4a90d9', style='dashed')
    g.edge('api', 'mw1', style='invis')

    g.edge('mw5', 'orch', label='任务分发', style='bold', color='#38a169')
    g.edge('mw5', 'auth', style='invis')
    g.edge('mw5', 'danger', style='invis')

    g.edge('orch', 'p_script', label='按配置选择', style='bold',
           color='#d69e2e', constraint='true')
    g.edge('orch', 'p_image', style='invis')
    g.edge('orch', 'p_video', style='invis')
    g.edge('orch', 'p_tts', style='invis')
    g.edge('orch', 'p_bgm', style='invis')
    g.edge('orch', 'p_edit', style='invis')
    g.edge('orch', 'p_log', style='invis')

    # 插件到外部
    g.edge('p_image', 'e1', style='dashed', color='#adb5bd', constraint='false')
    g.edge('p_image', 'e2', style='dashed', color='#adb5bd')
    g.edge('p_video', 'e3', style='dashed', color='#adb5bd')
    g.edge('p_tts', 'e4', style='dashed', color='#adb5bd')
    g.edge('p_edit', 'e5', style='dashed', color='#adb5bd')
    g.edge('gpu', 'e6', style='dashed', color='#adb5bd')

    save(g, '01_总体架构')


# ================================================================
# 图 2：流水线数据流
# ================================================================
def draw_pipeline():
    g = Digraph('pipeline', format='png')
    g.attr(rankdir='LR', splines='spline', nodesep='0.35', ranksep='0.55',
           fontname=FONT, bgcolor='white', dpi='150')
    g.attr('node', shape='box', style='rounded,filled',
           fontname=FONT, fontsize='10', penwidth='1.2')
    g.attr('edge', fontname=FONT, fontsize='9', color='#6c757d',
           penwidth='1.8', arrowsize='0.8')

    g.attr('graph', label=(
        '<<B><FONT POINT-SIZE="20">流水线 · 七阶段数据流</FONT></B>'
        '<BR/><FONT POINT-SIZE="11" COLOR="#6c757d">'
        '从一句话到成片  ·  每阶段完成即原子落盘  ·  失败降级进人工待办队列'
        '</FONT>>'), labelloc='t')

    stages = [
        ('s1', '① 剧本  script', '大模型写分镜',
         '输入：一句话题材\n输出：script.json\n字段：镜头/场景/人物/对白\n约束：JSON Schema'),
        ('s2', '② 出图  image', '文生图',
         '输入：image_prompt\n输出：shot_XX.png\n校验：可解码/尺寸/体积\n变体：多版本可选'),
        ('s3', '③ 视频  video', '图生视频',
         '输入：静帧 + prompt\n输出：shot_XX.mp4\n降级：失败转静态图\n参数：时长/首尾帧'),
        ('s4', '④ 配音  tts', '语音合成',
         '输入：对白文本\n输出：sXX_XX.mp3\n合并：shot_XX.mp3\n产出：字幕时间轴'),
        ('s5', '⑤ 配乐  bgm', '背景音乐',
         '输入：镜头情绪\n输出：bgm_track.mp3\n兜底：无音乐也能出片\n可选：本地曲库'),
        ('s6', '⑥ 剪辑  edit', '视频合成',
         '输入：图/视频+音频+字幕\n输出：chapter_XXX.mp4\n处理：拼接/字幕/转场\n优化：硬链接省空间'),
        ('s7', '⑦ 报表  report', '交付物',
         '输出：report.xlsx\n输出：cost.json\n输出：一致性报告\n输出：人工待办清单'),
    ]

    for i, (sid, title, desc, body) in enumerate(stages):
        color = '#38a169' if i < 6 else '#d69e2e'
        fill = '#e9f7ec' if i < 6 else '#fff9e6'
        g.node(sid, '<<B>%s</B><BR/><FONT COLOR="#6c757d" POINT-SIZE="9">'
                    '%s</FONT><BR/><BR/><FONT POINT-SIZE="9">%s</FONT>>'
               % (title.replace('&', '&amp;').replace('<', '&lt;'),
                  desc,
                  body.replace('&', '&amp;').replace('<', '&lt;')
                      .replace('\n', '<BR/>')),
               fillcolor=fill, color=color, width='2.6')

    for i in range(len(stages) - 1):
        g.edge(stages[i][0], stages[i + 1][0])

    # 状态与重入说明
    g.node('note',
           '<<B>状态与重入机制</B><BR/><BR/>'
           '<FONT POINT-SIZE="9">'
           '<B>断点续跑</B>：每阶段完成即写 state.json，重跑跳过已完成项<BR/>'
           '<B>完整性校验</B>：产物校验可解码/尺寸/体积，不合格进人工待办<BR/>'
           '<B>失败降级</B>：视频失败自动降级为静态图+转场，流水线不卡死<BR/>'
           '<B>成本记账</B>：每次插件调用记金额，按镜头/任务/日三层汇总'
           '</FONT>>',
           shape='box', style='rounded,filled', fillcolor='#f8f9fa',
           color='#adb5bd', width='6', fontsize='11')

    g.edge('s7', 'note', style='dashed', color='#adb5bd', arrowhead='none')

    save(g, '02_流水线数据流')


# ================================================================
# 图 3：安全与可回溯
# ================================================================
def draw_security():
    g = Digraph('security', format='png')
    g.attr(rankdir='TB', splines='spline', nodesep='0.3', ranksep='0.45',
           fontname=FONT, bgcolor='white', dpi='150')
    g.attr('node', shape='box', style='rounded,filled',
           fontname=FONT, fontsize='10', penwidth='1.2')
    g.attr('edge', fontname=FONT, fontsize='9', color='#6c757d',
           penwidth='1.6', arrowsize='0.7')

    g.attr('graph', label=(
        '<<B><FONT POINT-SIZE="20">安全边界与可回溯设计</FONT></B>'
        '<BR/><FONT POINT-SIZE="11" COLOR="#6c757d">'
        '五道关卡  ·  18 类危险操作  ·  四种回滚策略  ·  全部可撤销'
        '</FONT>>'), labelloc='t')

    # ---------- 1. 请求防护链 ----------
    with g.subgraph(name='c1') as c:
        c.attr(label='① 请求进入：五道关卡（顺序不可颠倒）',
               style='rounded,filled', fillcolor='#e9f7ec',
               color='#38a169', fontsize='13', fontcolor='#276749',
               penwidth='2', fontname=FONT)
        gates = [
            ('g1', '限流', '滑动窗口\n普通 600/min\n登录 10/min\n健康 600/min'),
            ('g2', '鉴权', 'HMAC-SHA256 签名\n7 天 TTL\n改密即吊销\n登出即失效'),
            ('g3', 'RBAC', '4 角色 × 27 权限点\nadmin 27 / op 23\nviewer 12 / guest 1\n路径→权限映射'),
            ('g4', '输入校验', '白名单字符\n长度上限 64\n拒绝保留名\n拒绝类型混淆'),
            ('g5', '危险确认', '一次性令牌\n参数哈希绑定\n5 分钟过期\n篡改即拒绝'),
        ]
        for gid, name, desc in gates:
            c.node(gid, '<<B>%s</B><BR/><BR/><FONT POINT-SIZE="9">%s</FONT>>'
                   % (name, desc.replace('\n', '<BR/>')),
                   fillcolor='white', color='#38a169', width='2.2')
        for i in range(len(gates) - 1):
            c.edge(gates[i][0], gates[i + 1][0], style='bold',
                   color='#38a169')

    # 缺陷说明
    g.node('bug',
           '<<B><FONT COLOR="#c53030">曾经的真实缺陷（已修复并验证）</FONT></B>'
           '<BR/><BR/><FONT POINT-SIZE="9">'
           '症状：任意角色可调用 /api/auth/enabled 关闭鉴权，'
           '使整个权限体系失效<BR/>'
           '根因：中间件用 path.startswith("/api/auth/") 做白名单，'
           '把需要权限检查的端点也放过了<BR/>'
           '修复：白名单改为精确匹配，'
           '只放行 /api/auth/status 与 /api/auth/login<BR/>'
           '验证：安全测试 20 项全部通过'
           '</FONT>>',
           shape='box', style='rounded,filled', fillcolor='#fff5f5',
           color='#c53030', width='8')

    g.edge('g5', 'bug', style='dashed', color='#adb5bd', arrowhead='none')

    # ---------- 2. 删除流程 ----------
    with g.subgraph(name='c2') as c:
        c.attr(label='② 破坏性操作：删除流程', style='rounded,filled',
               fillcolor='#fff5f5', color='#c53030', fontsize='13',
               fontcolor='#9b2c2c', penwidth='2', fontname=FONT)
        steps = [
            ('d1', '1. 前端二次确认', '显示影响范围与预览'),
            ('d2', '2. 申请确认令牌', '参数哈希绑定\n一次性 · 5 分钟 TTL'),
            ('d3', '3. 后端校验', '令牌 + 参数比对\n篡改即拒绝'),
            ('d4', '4. 移入回收站', '保留 7 天\n可按条目还原'),
            ('d5', '5. 飞书通知', '操作类型 / 发起人\n影响范围'),
        ]
        for sid, name, desc in steps:
            c.node(sid, '<<B>%s</B><BR/><FONT POINT-SIZE="9">%s</FONT>>'
                   % (name, desc.replace('\n', '<BR/>')),
                   fillcolor='white', color='#c53030', width='2')
        for i in range(len(steps) - 1):
            c.edge(steps[i][0], steps[i + 1][0], style='bold',
                   color='#c53030')

    # ---------- 3. 回滚策略 ----------
    with g.subgraph(name='c3') as c:
        c.attr(label='③ 任务运行中：四种回滚策略', style='rounded,filled',
               fillcolor='#fff9e6', color='#d69e2e', fontsize='13',
               fontcolor='#8a5a00', penwidth='2', fontname=FONT)
        policies = [
            ('p1', 'block 阻断', '直接拒绝\n等用户处理', '风险：无', '#38a169'),
            ('p2', 'wait 等待', '排队\n任务完成后自动执行', '风险：低', '#4a90d9'),
            ('p3', 'cancel 取消', '先取消运行中任务\n再回滚', '风险：中\n（丢进度）', '#d69e2e'),
            ('p4', 'force 强制', '不等任务\n直接回滚', '风险：高\n（数据不一致）', '#c53030'),
        ]
        for pid, name, desc, risk, col in policies:
            c.node(pid, '<<B>%s</B><BR/><BR/><FONT POINT-SIZE="9">%s'
                   '<BR/><BR/><FONT COLOR="%s">%s</FONT></FONT>>'
                   % (name, desc.replace('\n', '<BR/>'), col,
                      risk.replace('\n', '<BR/>')),
                   fillcolor='white', color=col, width='2')

    # ---------- 4. 版本体系 ----------
    with g.subgraph(name='c4') as c:
        c.attr(label='④ 三层版本体系', style='rounded,filled',
               fillcolor='#f7f0ff', color='#805ad5', fontsize='13',
               fontcolor='#553098', penwidth='2', fontname=FONT)
        versions = [
            ('v1', '剧本版本', 'chapter_XXX/history/script/\n每次改剧本自动归档\n可回滚任一历史'),
            ('v2', '镜头变体', 'images/variants/shot_XXX/\n多版本共存\n可对比与切换'),
            ('v3', '项目快照', 'project/snapshots/\n时间戳_名称/\n可全量还原'),
        ]
        for vid, name, desc in versions:
            c.node(vid, '<<B>%s</B><BR/><BR/><FONT POINT-SIZE="9">%s</FONT>>'
                   % (name, desc.replace('\n', '<BR/>')),
                   fillcolor='white', color='#805ad5', width='2.4')

    save(g, '03_安全与可回溯')


if __name__ == '__main__':
    print("绘制架构图...")
    print()
    draw_overview()
    draw_pipeline()
    draw_security()
    print()
    print("输出目录:", OUT_DIR)
    for f in sorted(os.listdir(OUT_DIR)):
        p = os.path.join(OUT_DIR, f)
        print("  %-32s %7.1f KB" % (f, os.path.getsize(p) / 1024))
