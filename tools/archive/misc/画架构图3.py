# -*- coding: utf-8 -*-
"""用 graphviz 绘制架构图（修正布局版）。

关键：用 rank=same 强制同层节点横向排列。
"""
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

DOT_BIN = r'C:\Program Files\Graphviz\bin'
os.environ['PATH'] = DOT_BIN + os.pathsep + os.environ.get('PATH', '')

from graphviz import Digraph

OUT_DIR = r'D:\deepseek文件区\manju\架构图'
os.makedirs(OUT_DIR, exist_ok=True)

FONT = 'Microsoft YaHei'


def save(g, name):
    base = os.path.join(OUT_DIR, name)
    for fmt in ('png', 'svg'):
        try:
            g.format = fmt
            g.render(base, cleanup=True)
            print("  ✅ %s.%s" % (name, fmt))
        except Exception as e:
            print("  ❌ %s.%s: %s" % (name, fmt, str(e)[:120]))


# ================================================================
# 图 1：总体架构（横向分层）
# ================================================================
def draw_overview():
    g = Digraph('overview', format='png')
    g.attr(rankdir='TB', splines='line', nodesep='0.3', ranksep='0.5',
           fontname=FONT, bgcolor='white', dpi='140')
    g.attr('node', shape='box', style='rounded,filled',
           fontname=FONT, fontsize='10', penwidth='1.2', margin='0.08,0.05')
    g.attr('edge', color='#495057', penwidth='1.6', arrowsize='0.6')

    g.attr('graph', label=(
        '<<B><FONT POINT-SIZE="26">AI 漫剧自动化生产平台 · 总体架构</FONT></B>'
        '<BR/><FONT POINT-SIZE="12" COLOR="#6c757d">'
        '四层架构  ·  22 个可替换 AI Provider  ·  110 个 API 端点  ·  15 个管理页面'
        '</FONT>>'), labelloc='t', labeljust='c', margin='0.3')

    # ========== 表现层 ==========
    with g.subgraph(name='cluster_p') as c:
        c.attr(label='  表现层  ', style='rounded,filled',
               fillcolor='#e8f5ff', color='#4a90d9', penwidth='2.5',
               fontsize='14', fontcolor='#2b5f8f', fontname=FONT)
        c.node('web', '<<B>Web 单页应用</B><BR/><FONT POINT-SIZE="9">'
                      '15 页面 / 原生 JS / 175KB</FONT>>',
               fillcolor='white', color='#4a90d9', width='2.4')
        c.node('cli', '<<B>CLI</B><BR/><FONT POINT-SIZE="9">'
                      '同一套核心 / PyInstaller</FONT>>',
               fillcolor='white', color='#4a90d9', width='2.4')
        c.node('rest', '<<B>REST API</B><BR/><FONT POINT-SIZE="9">'
                       '110 个端点 / JSON</FONT>>',
               fillcolor='white', color='#4a90d9', width='2.4')
        with c.subgraph() as s:
            s.attr(rank='same')
            s.node('web')
            s.node('cli')
            s.node('rest')

    # ========== 服务层 ==========
    with g.subgraph(name='cluster_s') as c:
        c.attr(label='  服务层 · 中间件链（顺序不可颠倒）  ',
               style='rounded,filled', fillcolor='#e9f7ec', color='#38a169',
               penwidth='2.5', fontsize='14', fontcolor='#276749',
               fontname=FONT)
        gates = [
            ('g1', '限流', '600/min\n登录 10/min'),
            ('g2', '鉴权', 'HMAC 签名\n7天TTL·改密吊销'),
            ('g3', 'RBAC', '4角色·27权限'),
            ('g4', '危险确认', '一次性令牌\n参数哈希'),
            ('g5', '路由', '110 端点'),
        ]
        for gid, name, desc in gates:
            c.node(gid, '<<B>%s</B><BR/><FONT POINT-SIZE="9">%s</FONT>>'
                   % (name, desc.replace('\n', '<BR/>')),
                   fillcolor='white', color='#38a169', width='1.9')
        with c.subgraph() as s:
            s.attr(rank='same')
            for gid, _, _ in gates:
                s.node(gid)
        for i in range(len(gates) - 1):
            c.edge(gates[i][0], gates[i + 1][0], style='bold',
                   color='#38a169', penwidth='2')

    # ========== 核心层 ==========
    with g.subgraph(name='cluster_c') as c:
        c.attr(label='  核心层  ', style='rounded,filled',
               fillcolor='#fff9e6', color='#d69e2e', penwidth='2.5',
               fontsize='14', fontcolor='#8a5a00', fontname=FONT)

        groups = [
            ('grp1', '编排与状态',
             [('orch', 'orchestrator', '七阶段主控'),
              ('prog', 'progress', '三层进度')]),
            ('grp2', '持久化',
             [('store', 'store', '跨进程同步'),
              ('ver', 'versioning', '版本/变体')]),
            ('grp3', '回滚防护',
             [('guard', 'rollback_guard', '四重校验'),
              ('pol', 'rollback_policy', '四种策略')]),
            ('grp4', '鉴权校验',
             [('auth', 'auth', 'PBKDF2·RBAC'),
              ('dang', 'danger', '18类危险操作')]),
            ('grp5', '成本资源',
             [('spend', 'spend', '三层记账'),
              ('gpu', 'gpu', '显存监控')]),
            ('grp6', '质量可观测',
             [('cons', 'consistency', '一致性'),
              ('alert', 'alerting', '告警')]),
        ]

        for gid, gname, items in groups:
            with c.subgraph(name='cluster_' + gid) as cg:
                cg.attr(label=gname, style='rounded,filled',
                        fillcolor='#fffdf5', color='#e0b84a',
                        fontname=FONT, fontsize='10', color_edge='#e0b84a')
                for nid, n1, n2 in items:
                    cg.node(nid, '<<B>%s</B><BR/><FONT POINT-SIZE="8">%s</FONT>>'
                            % (n1, n2), fillcolor='white', color='#d69e2e',
                            width='1.5')
                with cg.subgraph() as s:
                    s.attr(rank='same')
                    for nid, _, _ in items:
                        s.node(nid)
            with c.subgraph() as s:
                s.attr(rank='same')
                s.node(items[0][0])

        # 六个分组横排
        with c.subgraph() as s:
            s.attr(rank='same')
            for gid, gname, items in groups:
                s.node(items[0][0])

    # ========== 插件层 ==========
    with g.subgraph(name='cluster_pl') as c:
        c.attr(label='  插件层 · 7 类能力 / 22 个实现 · 统一签名  ',
               style='rounded,filled', fillcolor='#f7f0ff', color='#805ad5',
               penwidth='2.5', fontsize='14', fontcolor='#553098',
               fontname=FONT)

        plugins = [
            ('ps', '写剧本 (10)', 'deepseek doubao glm\nkimi qwen openai\nollama siliconflow\nmock manual'),
            ('pi', '画图 (8)', 'comfyui sdwebui sdxl\nrealistic doubao\nopenai_image\nplaceholder manual'),
            ('pv', '做视频 (7)', 'kling jimeng hailuo\nvidu blender\nnull manual'),
            ('pt', '配音 (4)', 'edge volc\nmock manual'),
            ('pb', '配乐 (4)', 'synth library\nnone manual'),
            ('pe', '剪辑 (5)', 'auto_cut rhythm\nlipsync pack\nmanual'),
            ('pl', '日志 (4)', 'excel csv\njsonl console'),
        ]
        for pid, label, members in plugins:
            c.node(pid, '<<B>%s</B><BR/><BR/><FONT POINT-SIZE="8">%s</FONT>>'
                   % (label, members.replace('\n', '<BR/>')),
                   fillcolor='white', color='#805ad5', width='1.8')
        with c.subgraph() as s:
            s.attr(rank='same')
            for pid, _, _ in plugins:
                s.node(pid)

    # ========== 外部依赖 ==========
    with g.subgraph(name='cluster_e') as c:
        c.attr(label='  外部依赖  ', style='rounded,filled',
               fillcolor='#f6f6f6', color='#adb5bd', penwidth='2.5',
               fontsize='14', fontcolor='#495057', fontname=FONT)
        exts = [
            ('e1', 'ComfyUI', '本地推理'),
            ('e2', '火山方舟', 'Seedream/Seedance'),
            ('e3', '可灵/即梦', '云端视频'),
            ('e4', 'edge-tts', '语音合成'),
            ('e5', 'ffmpeg', '视频合成'),
            ('e6', 'nvidia-smi', '显存采样'),
        ]
        for eid, name, desc in exts:
            c.node(eid, '<<B>%s</B><BR/><FONT POINT-SIZE="8">%s</FONT>>'
                   % (name, desc), fillcolor='white', color='#adb5bd',
                   width='1.6')
        with c.subgraph() as s:
            s.attr(rank='same')
            for eid, _, _ in exts:
                s.node(eid)

    # ========== 层间连接 ==========
    g.edge('web', 'g1', style='invis')
    g.edge('cli', 'g1', style='invis')
    g.edge('rest', 'g1', style='invis')

    g.edge('g1', 'orch', style='invis')
    g.edge('g2', 'store', style='invis')
    g.edge('g3', 'guard', style='invis')
    g.edge('g4', 'auth', style='invis')
    g.edge('g5', 'spend', style='invis')

    g.edge('grp1', 'ps', style='invis')
    g.edge('grp2', 'pi', style='invis')
    g.edge('grp3', 'pv', style='invis')
    g.edge('grp4', 'pt', style='invis')
    g.edge('grp5', 'pb', style='invis')
    g.edge('grp6', 'pe', style='invis')

    g.edge('ps', 'e1', style='invis')
    g.edge('pi', 'e2', style='invis')
    g.edge('pv', 'e3', style='invis')
    g.edge('pt', 'e4', style='invis')
    g.edge('pe', 'e5', style='invis')
    g.edge('gpu', 'e6', style='invis')

    save(g, '01_总体架构')


if __name__ == '__main__':
    print("绘制...")
    draw_overview()
    print()
    print("输出:", OUT_DIR)
    for f in sorted(os.listdir(OUT_DIR)):
        if f.startswith('01_'):
            p = os.path.join(OUT_DIR, f)
            print("  %-30s %7.1f KB" % (f, os.path.getsize(p) / 1024))
