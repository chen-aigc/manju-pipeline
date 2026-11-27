# -*- coding: utf-8 -*-
"""用 PIL 绘制三张架构图（PNG）。"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding='utf-8')

OUT_DIR = r'D:\deepseek文件区\manju\架构图'
os.makedirs(OUT_DIR, exist_ok=True)

# ---------- 字体 ----------
FONT_CANDIDATES = [
    r'C:\Windows\Fonts\msyh.ttc',
    r'C:\Windows\Fonts\msyhbd.ttc',
    r'C:\Windows\Fonts\simhei.ttf',
    r'C:\Windows\Fonts\segoeui.ttf',
]


def get_font(size, bold=False):
    cands = [r'C:\Windows\Fonts\msyhbd.ttc',
             r'C:\Windows\Fonts\msyh.ttc',
             r'C:\Windows\Fonts\simhei.ttf'] if bold else FONT_CANDIDATES
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------- 调色板 ----------
C_BG = (255, 255, 255)
C_TEXT = (33, 37, 41)
C_MUTED = (108, 117, 125)
C_LINE = (206, 212, 218)

# 四层配色
C_PRESENT = (232, 245, 255)   # 表现层 浅蓝
C_PRESENT_B = (74, 144, 217)
C_SERVICE = (233, 247, 236)   # 服务层 浅绿
C_SERVICE_B = (56, 161, 105)
C_CORE = (255, 249, 230)      # 核心层 浅黄
C_CORE_B = (214, 158, 46)
C_PLUGIN = (247, 240, 255)    # 插件层 浅紫
C_PLUGIN_B = (128, 90, 213)
C_EXT = (246, 246, 246)       # 外部 灰
C_EXT_B = (134, 142, 150)


def rounded(draw, box, fill, outline=None, width=2, radius=10):
    draw.rounded_rectangle(box, radius=radius, fill=fill,
                           outline=outline, width=width)


def text_center(draw, box, text, font, fill=C_TEXT):
    x0, y0, x1, y1 = box
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((x0 + (x1 - x0 - tw) / 2, y0 + (y1 - y0 - th) / 2 - bbox[1]),
              text, font=font, fill=fill)


def text_left(draw, xy, text, font, fill=C_TEXT):
    draw.text(xy, text, font=font, fill=fill)


def arrow(draw, x1, y1, x2, y2, color=C_MUTED, width=2):
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    # 箭头
    import math
    ang = math.atan2(y2 - y1, x2 - x1)
    size = 8
    for off in (-0.5, 0.5):
        draw.line([(x2, y2),
                   (x2 - size * math.cos(ang - off * 2),
                    y2 - size * math.sin(ang - off * 2))],
                  fill=color, width=width)


# ================================================================
# 图 1：总体架构
# ================================================================
def draw_overview():
    W, H = 1800, 1450
    img = Image.new('RGB', (W, H), C_BG)
    d = ImageDraw.Draw(img)

    f_title = get_font(38, bold=True)
    f_layer = get_font(24, bold=True)
    f_box = get_font(19)
    f_box_b = get_font(19, bold=True)
    f_small = get_font(16)
    f_tiny = get_font(14)

    # 标题
    text_left(d, (60, 40), 'AI 漫剧自动化生产平台 · 总体架构', f_title)
    text_left(d, (60, 95), '四层架构 / 22 个可替换 AI Provider / 110 个 API 端点',
              f_small, C_MUTED)

    x0, x1 = 60, W - 60
    y = 150

    # ---------- 表现层 ----------
    h = 120
    rounded(d, (x0, y, x1, y + h), C_PRESENT, C_PRESENT_B)
    text_left(d, (x0 + 20, y + 12), '表现层', f_layer, C_PRESENT_B)

    bw = (x1 - x0 - 60 - 40) // 3
    bx = x0 + 30
    by = y + 52
    bh = 52
    for label, sub in [
        ('Web 单页应用', '15 个页面 / 原生 JS / 175 KB'),
        ('CLI', '同一套核心 / PyInstaller 打包'),
        ('REST API', '110 个端点 / JSON'),
    ]:
        rounded(d, (bx, by, bx + bw, by + bh), (255, 255, 255), C_PRESENT_B, 1)
        text_center(d, (bx, by + 4, bx + bw, by + 30), label, f_box_b)
        text_center(d, (bx, by + 28, bx + bw, by + bh), sub, f_tiny, C_MUTED)
        bx += bw + 20

    y += h + 40

    # ---------- 服务层 ----------
    h = 130
    rounded(d, (x0, y, x1, y + h), C_SERVICE, C_SERVICE_B)
    text_left(d, (x0 + 20, y + 12), '服务层 · 中间件链', f_layer, C_SERVICE_B)

    chain = ['限流', '鉴权\nRBAC', '权限判定', '危险确认', '路由']
    cw = 200
    gap = 40
    total = len(chain) * cw + (len(chain) - 1) * gap
    cx = x0 + (x1 - x0 - total) // 2
    cy = y + 55
    ch = 58
    for item in chain:
        rounded(d, (cx, cy, cx + cw, cy + ch), (255, 255, 255), C_SERVICE_B, 1)
        if '\n' in item:
            a, b = item.split('\n')
            text_center(d, (cx, cy + 6, cx + cw, cy + 30), a, f_box_b)
            text_center(d, (cx, cy + 30, cx + cw, cy + ch), b, f_tiny, C_MUTED)
        else:
            text_center(d, (cx, cy, cx + cw, cy + ch), item, f_box_b)
        if item != chain[-1]:
            arrow(d, cx + cw + 4, cy + ch / 2, cx + cw + gap - 4,
                  cy + ch / 2, C_SERVICE_B)
        cx += cw + gap

    y += h + 40

    # ---------- 核心层 ----------
    core_y = y
    core_h = 430
    rounded(d, (x0, core_y, x1, core_y + core_h), C_CORE, C_CORE_B)
    text_left(d, (x0 + 20, core_y + 12), '核心层', f_layer, C_CORE_B)

    # 6 个分组
    groups = [
        ('编排与状态', ['orchestrator 编排主控', 'progress 三层进度',
                       'runtime 运行注册', 'state 状态机']),
        ('持久化', ['store 跨进程同步', 'versioning 版本/变体',
                   'trash 回收站', 'atomic 原子写']),
        ('回滚防护', ['rollback_guard 前置校验',
                     'rollback_policy 四策略',
                     'integrity 完整性']),
        ('鉴权与确认', ['auth 4角色/27权限', 'danger 18类危险操作',
                       'validate 统一校验']),
        ('成本与资源', ['spend 三层记账', 'gpu 显存监控',
                       'resources 扫描/清理', 'ratelimit 三层限流']),
        ('质量与可观测', ['consistency 一致性', 'story_state 剧情状态',
                        'alerting 告警', 'assets_mgr 素材']),
    ]

    gw = (x1 - x0 - 40 - 5 * 15) // 6
    gx = x0 + 20
    gy = core_y + 50
    gh = core_h - 70
    for gname, items in groups:
        rounded(d, (gx, gy, gx + gw, gy + gh), (255, 255, 255), C_CORE_B, 1)
        # 分组标题
        d.rectangle((gx, gy, gx + gw, gy + 36), fill=C_CORE_B)
        text_center(d, (gx, gy, gx + gw, gy + 36), gname, f_box_b,
                    (255, 255, 255))
        iy = gy + 46
        for it in items:
            rounded(d, (gx + 8, iy, gx + gw - 8, iy + 52), (252, 252, 252),
                    C_LINE, 1, 6)
            # 自动换行
            words = it.split(' ')
            if len(words) > 1:
                text_center(d, (gx + 10, iy + 4, gx + gw - 10, iy + 28),
                            words[0], f_tiny, C_TEXT)
                text_center(d, (gx + 10, iy + 26, gx + gw - 10, iy + 50),
                            ' '.join(words[1:]), f_tiny, C_MUTED)
            else:
                text_center(d, (gx + 10, iy, gx + gw - 10, iy + 52),
                            it, f_tiny)
            iy += 60
        gx += gw + 15

    y = core_y + core_h + 40

    # ---------- 插件层 ----------
    plug_h = 290
    rounded(d, (x0, y, x1, y + plug_h), C_PLUGIN, C_PLUGIN_B)
    text_left(d, (x0 + 20, y + 12), '插件层 · 7 类能力 / 22 个实现 · 统一签名',
              f_layer, C_PLUGIN_B)

    kinds = [
        ('写剧本', 'script', 10, 'deepseek  doubao  glm\nkimi  qwen  openai\nollama  siliconflow\nmock  manual'),
        ('画图', 'image', 8, 'comfyui  sdwebui  sdxl\nrealistic  doubao\nopenai_image\nplaceholder  manual'),
        ('做视频', 'video', 7, 'kling  jimeng  hailuo\nvidu  blender\nnull  manual'),
        ('配音', 'tts', 4, 'edge  volc  mock  manual'),
        ('背景音乐', 'bgm', 4, 'synth  library\nnone  manual'),
        ('剪辑', 'edit', 5, 'auto_cut  rhythm\nlipsync  pack  manual'),
        ('日志', 'log', 4, 'excel  csv  jsonl\nconsole'),
    ]
    kw = (x1 - x0 - 40 - 6 * 12) // 7
    kx = x0 + 20
    ky = y + 52
    kh = plug_h - 72
    for kname, kcode, cnt, members in kinds:
        rounded(d, (kx, ky, kx + kw, ky + kh), (255, 255, 255), C_PLUGIN_B, 1)
        d.rectangle((kx, ky, kx + kw, ky + 32), fill=C_PLUGIN_B)
        text_center(d, (kx, ky, kx + kw, ky + 32),
                    '%s (%d)' % (kname, cnt), f_box_b, (255, 255, 255))
        # 代码名
        text_center(d, (kx, ky + 34, kx + kw, ky + 56), kcode, f_tiny,
                    C_MUTED)
        # 成员
        ly = ky + 62
        for line in members.split('\n'):
            text_center(d, (kx + 4, ly, kx + kw - 4, ly + 20), line,
                        f_tiny, C_TEXT)
            ly += 22
        kx += kw + 12

    y += plug_h + 40

    # ---------- 外部依赖 ----------
    ext_h = 90
    rounded(d, (x0, y, x1, y + ext_h), C_EXT, C_EXT_B)
    text_left(d, (x0 + 20, y + 10), '外部依赖', f_layer, C_EXT_B)
    ext_items = ['ComfyUI\n本地推理', '火山方舟\nSeedream/Seedance',
                 '可灵 / 即梦\n云端视频', 'edge-tts\n语音合成',
                 'ffmpeg\n视频合成', 'nvidia-smi\n显存采样']
    ew = (x1 - x0 - 40 - 5 * 15) // 6
    ex = x0 + 20
    ey = y + 44
    for it in ext_items:
        rounded(d, (ex, ey, ex + ew, ey + 38), (255, 255, 255), C_EXT_B, 1, 6)
        a, b = it.split('\n')
        text_center(d, (ex, ey + 1, ex + ew, ey + 19), a, f_tiny, C_TEXT)
        text_center(d, (ex, ey + 19, ex + ew, ey + 37), b, f_tiny, C_MUTED)
        ex += ew + 15

    # 层间箭头（左侧）
    label_x = x0 - 0
    img.save(os.path.join(OUT_DIR, '01_总体架构.png'))
    print("✅ 01_总体架构.png  %dx%d" % (W, H))


# ================================================================
# 图 2：流水线数据流
# ================================================================
def draw_pipeline():
    W, H = 1900, 1180
    img = Image.new('RGB', (W, H), C_BG)
    d = ImageDraw.Draw(img)

    f_title = get_font(38, bold=True)
    f_stage = get_font(22, bold=True)
    f_box = get_font(17)
    f_small = get_font(15)
    f_tiny = get_font(14)

    text_left(d, (60, 40), '流水线 · 七阶段数据流', f_title)
    text_left(d, (60, 95),
              '从一句话到成片 · 每阶段完成即原子落盘 · 失败降级进人工待办队列',
              f_small, C_MUTED)

    stages = [
        ('① 剧本', 'script', '大模型写分镜',
         ['输入：一句话题材', '输出：script.json',
          '字段：镜头/场景/人物/对白', '约束：JSON Schema']),
        ('② 出图', 'image', '文生图',
         ['输入：image_prompt', '输出：shot_XX.png',
          '校验：可解码/尺寸/体积', '变体：多版本可选']),
        ('③ 视频', 'video', '图生视频',
         ['输入：静帧 + prompt', '输出：shot_XX.mp4',
          '降级：失败转静态图', '参数：时长/首尾帧']),
        ('④ 配音', 'tts', '语音合成',
         ['输入：对白文本', '输出：sXX_XX.mp3',
          '合并：shot_XX.mp3', '产出：字幕时间轴']),
        ('⑤ 配乐', 'bgm', '背景音乐',
         ['输入：镜头情绪', '输出：bgm_track.mp3',
          '兜底：无音乐也能出片', '可选：本地曲库']),
        ('⑥ 剪辑', 'edit', '视频合成',
         ['输入：图/视频+音频+字幕', '输出：chapter_XXX.mp4',
          '处理：拼接/字幕/转场', '硬链接：省空间']),
        ('⑦ 报表', 'report', '交付物',
         ['输出：report.xlsx', '输出：cost.json',
          '输出：一致性报告', '输出：人工待办清单']),
    ]

    x0, x1 = 60, W - 60
    n = len(stages)
    sw = (x1 - x0 - (n - 1) * 24) // n
    sy = 180
    sh = 380

    for i, (title, code, desc, items) in enumerate(stages):
        sx = x0 + i * (sw + 24)

        # 阶段框
        color = C_SERVICE if i < 6 else C_CORE
        border = C_SERVICE_B if i < 6 else C_CORE_B
        rounded(d, (sx, sy, sx + sw, sy + sh), (255, 255, 255), border, 2)

        # 标题条
        d.rectangle((sx, sy, sx + sw, sy + 70), fill=border)
        text_center(d, (sx, sy + 6, sx + sw, sy + 38), title, f_stage,
                    (255, 255, 255))
        text_center(d, (sx, sy + 38, sx + sw, sy + 64),
                    '%s · %s' % (code, desc), f_tiny, (240, 240, 240))

        # 内容
        iy = sy + 88
        for it in items:
            rounded(d, (sx + 10, iy, sx + sw - 10, iy + 46), (250, 250, 250),
                    C_LINE, 1, 6)
            # 拆 "标签：内容"
            if '：' in it:
                a, b = it.split('：', 1)
                text_center(d, (sx + 12, iy + 2, sx + sw - 12, iy + 24),
                            a + '：', f_tiny, C_MUTED)
                text_center(d, (sx + 12, iy + 22, sx + sw - 12, iy + 44),
                            b, f_tiny, C_TEXT)
            else:
                text_center(d, (sx + 12, iy, sx + sw - 12, iy + 46),
                            it, f_tiny)
            iy += 54

        # 箭头
        if i < n - 1:
            arrow(d, sx + sw + 2, sy + sh / 2, sx + sw + 22, sy + sh / 2,
                  C_MUTED, 2)

    # 底部：产物链
    cy = sy + sh + 50
    text_left(d, (x0, cy), '产物链', f_stage)
    cy += 40

    artifacts = [
        ('script.json', '剧本', C_SERVICE_B),
        ('images/*.png', '静帧', C_SERVICE_B),
        ('videos/*.mp4', '视频片段', C_SERVICE_B),
        ('audio/*.mp3', '配音+字幕', C_SERVICE_B),
        ('chapter.mp4', '成片', C_CORE_B),
        ('manual_todo/', '人工待办', (220, 100, 100)),
    ]
    aw = (x1 - x0 - (len(artifacts) - 1) * 30) // len(artifacts)
    ax = x0
    for name, label, col in artifacts:
        rounded(d, (ax, cy, ax + aw, cy + 70), (255, 255, 255), col, 2)
        text_center(d, (ax, cy + 8, ax + aw, cy + 36), name, f_box, C_TEXT)
        text_center(d, (ax, cy + 36, ax + aw, cy + 62), label, f_tiny, col)
        if label != '人工待办':
            arrow(d, ax + aw + 2, cy + 35, ax + aw + 26, cy + 35, C_MUTED, 2)
        ax += aw + 30

    # 状态与断点续跑说明
    ny = cy + 110
    rounded(d, (x0, ny, x1, ny + 150), (248, 249, 250), C_LINE, 2)
    text_left(d, (x0 + 24, ny + 16), '状态与重入', f_stage)

    notes = [
        ('断点续跑', '每阶段完成即写入 state.json，中断后重跑自动跳过已完成项'),
        ('完整性校验', '每个产物落盘后校验可解码性 / 尺寸 / 体积，不合格写入人工待办而非中断'),
        ('失败降级', '视频生成失败自动降级为静态图 + 转场，保证流水线不卡死'),
        ('成本记账', '每次插件调用记录金额，按镜头 / 任务 / 日三层汇总'),
    ]
    iy = ny + 52
    for label, desc in notes:
        d.rectangle((x0 + 26, iy + 5, x0 + 34, iy + 13), fill=C_CORE_B)
        text_left(d, (x0 + 44, iy), label, f_small, C_TEXT)
        text_left(d, (x0 + 180, iy), desc, f_tiny, C_MUTED)
        iy += 26

    img.save(os.path.join(OUT_DIR, '02_流水线数据流.png'))
    print("✅ 02_流水线数据流.png  %dx%d" % (W, H))


# ================================================================
# 图 3：安全与可回溯
# ================================================================
def draw_security():
    W, H = 1800, 1500
    img = Image.new('RGB', (W, H), C_BG)
    d = ImageDraw.Draw(img)

    f_title = get_font(38, bold=True)
    f_h = get_font(24, bold=True)
    f_box = get_font(17)
    f_box_b = get_font(17, bold=True)
    f_small = get_font(15)
    f_tiny = get_font(13)

    text_left(d, (60, 40), '安全边界与可回溯设计', f_title)
    text_left(d, (60, 95), '四重防护 · 18 类危险操作 · 全部可撤销', f_small, C_MUTED)

    x0, x1 = 60, W - 60

    # ---------- 上半：请求进入的防护链 ----------
    y = 145
    rounded(d, (x0, y, x1, y + 330), (250, 251, 252), C_LINE, 2)
    text_left(d, (x0 + 24, y + 14), '① 请求进入：五道关卡', f_h)

    gates = [
        ('限流', '滑动窗口\n普通 600/min\n登录 10/min'),
        ('鉴权', 'HMAC 签名\n7 天 TTL\n改密即吊销'),
        ('RBAC', '4 角色\n27 权限点\n路径→权限映射'),
        ('输入校验', '白名单字符\n长度上限\n保留名'),
        ('危险确认', '一次性令牌\n参数哈希\n5 分钟过期'),
    ]
    gw = 260
    gap = 60
    total = len(gates) * gw + (len(gates) - 1) * gap
    gx = x0 + (x1 - x0 - total) // 2
    gy = y + 62
    gh = 110
    for i, (name, desc) in enumerate(gates):
        rounded(d, (gx, gy, gx + gw, gy + gh), (255, 255, 255),
                C_SERVICE_B, 2)
        text_center(d, (gx, gy + 10, gx + gw, gy + 40), name, f_box_b)
        ly = gy + 46
        for line in desc.split('\n'):
            text_center(d, (gx + 6, ly, gx + gw - 6, ly + 20), line,
                        f_tiny, C_MUTED)
            ly += 20
        if i < len(gates) - 1:
            arrow(d, gx + gw + 6, gy + gh / 2, gx + gw + gap - 6,
                  gy + gh / 2, C_SERVICE_B, 2)
        gx += gw + gap

    # 底部说明
    text_left(d, (x0 + 24, y + 190),
              '注意：中间件顺序不可颠倒 —— 限流必须在鉴权之前（防暴力破解），'
              '鉴权必须在权限判定之前（拿到身份才能判权）。',
              f_small, C_MUTED)
    text_left(d, (x0 + 24, y + 220),
              '曾有的缺陷：/api/auth/* 走 startswith 白名单，'
              '导致任意角色可调 /api/auth/enabled 关闭鉴权，使整个权限体系失效。已修复。',
              f_small, (200, 80, 80))
    text_left(d, (x0 + 24, y + 250),
              '修复方式：白名单改为精确匹配 ("/api/auth/status", "/api/auth/login")，'
              '其余一律走完整鉴权链。',
              f_small, (56, 161, 105))
    text_left(d, (x0 + 24, y + 285),
              '验证：安全测试 20 项 —— 路径穿越 / 越权 / 令牌伪造 / 危险操作绕过 / '
              '命令注入 / 信息泄露 / 资源耗尽，当前 0 高危。',
              f_small, C_TEXT)

    y += 360

    # ---------- 中间：删除与回滚的双保险 ----------
    rounded(d, (x0, y, x1, y + 340), (250, 251, 252), C_LINE, 2)
    text_left(d, (x0 + 24, y + 14), '② 破坏性操作：双重保险', f_h)

    # 左：删除流程
    lx = x0 + 24
    lw = (x1 - x0 - 72) // 2
    ly = y + 62
    rounded(d, (lx, ly, lx + lw, ly + 250), (255, 255, 255), (220, 100, 100), 2)
    text_left(d, (lx + 16, ly + 10), '删除流程', f_box_b, (200, 80, 80))

    steps = [
        ('1', '前端二次确认', '显示影响范围与预览'),
        ('2', '申请确认令牌', '参数哈希绑定，一次性，5 分钟 TTL'),
        ('3', '后端校验', '令牌 + 参数比对，篡改即拒绝'),
        ('4', '移入回收站', '保留 7 天，可按条目还原'),
        ('5', '飞书通知', '操作类型 / 发起人 / 影响范围'),
    ]
    sy2 = ly + 44
    for num, title, desc in steps:
        # 序号圈
        d.ellipse((lx + 16, sy2 + 4, lx + 40, sy2 + 28), fill=(220, 100, 100))
        text_center(d, (lx + 16, sy2 + 4, lx + 40, sy2 + 28), num,
                    f_tiny, (255, 255, 255))
        text_left(d, (lx + 50, sy2 + 4), title, f_small, C_TEXT)
        text_left(d, (lx + 50, sy2 + 24), desc, f_tiny, C_MUTED)
        sy2 += 40

    # 右：回滚判断链
    rx = lx + lw + 24
    rounded(d, (rx, ly, rx + lw, ly + 250), (255, 255, 255), C_CORE_B, 2)
    text_left(d, (rx + 16, ly + 10), '回滚前置校验（四重判断）', f_box_b, C_CORE_B)

    checks = [
        ('① 版本存在性', '目标版本记录存在且文件在位'),
        ('② 文件完整性', '可解码 / 尺寸 / 体积校验'),
        ('③ 任务运行态', '有任务在跑 → 按策略处理'),
        ('④ 内容一致性', '与当前完全相同则跳过'),
        ('⑤ 差异统计', '会改几个镜头，展示给用户'),
        ('⑥ 磁盘空间', '不足以备份则警告'),
    ]
    cy2 = ly + 44
    for name, desc in checks:
        text_left(d, (rx + 20, cy2), name, f_small, C_TEXT)
        text_left(d, (rx + 180, cy2), desc, f_tiny, C_MUTED)
        cy2 += 32

    y += 370

    # ---------- 下部：四种回滚策略 ----------
    rounded(d, (x0, y, x1, y + 200), (250, 251, 252), C_LINE, 2)
    text_left(d, (x0 + 24, y + 14), '③ 任务运行中：四种回滚策略', f_h)

    policies = [
        ('block 阻断', '直接拒绝，等用户处理', '无', (56, 161, 105)),
        ('wait 等待', '排队，任务完成后自动执行', '低', (74, 144, 217)),
        ('cancel 取消', '先取消运行中任务再回滚', '中（丢进度）', (214, 158, 46)),
        ('force 强制', '不等任务直接回滚', '高（数据不一致）', (220, 100, 100)),
    ]
    pw = (x1 - x0 - 48 - 3 * 20) // 4
    px = x0 + 24
    py = y + 58
    ph = 120
    for name, desc, risk, col in policies:
        rounded(d, (px, py, px + pw, py + ph), (255, 255, 255), col, 2)
        d.rectangle((px, py, px + pw, py + 34), fill=col)
        text_center(d, (px, py, px + pw, py + 34), name, f_box_b,
                    (255, 255, 255))
        text_center(d, (px + 8, py + 42, px + pw - 8, py + 66), desc,
                    f_tiny, C_TEXT)
        text_center(d, (px + 8, py + 74, px + pw - 8, py + 100),
                    '风险：' + risk, f_tiny, col)
        px += pw + 20

    y += 230

    # ---------- 版本体系 ----------
    rounded(d, (x0, y, x1, y + 180), (250, 251, 252), C_LINE, 2)
    text_left(d, (x0 + 24, y + 14), '④ 三层版本体系', f_h)

    versions = [
        ('剧本版本', 'chapter_XXX/history/script/', '每次改剧本自动归档，可回滚任一历史'),
        ('镜头变体', 'images/variants/shot_XXX/', '多版本共存，可对比与切换'),
        ('项目快照', 'project/snapshots/<ts>_<name>/', '整个项目状态存档，可全量还原'),
    ]
    vw = (x1 - x0 - 48 - 2 * 20) // 3
    vx = x0 + 24
    vy = y + 56
    for name, path, desc in versions:
        rounded(d, (vx, vy, vx + vw, vy + 100), (255, 255, 255), C_PLUGIN_B, 2)
        text_center(d, (vx, vy + 6, vx + vw, vy + 32), name, f_box_b)
        text_center(d, (vx + 6, vy + 34, vx + vw - 6, vy + 58), path,
                    f_tiny, C_MUTED)
        text_center(d, (vx + 6, vy + 62, vx + vw - 6, vy + 90), desc,
                    f_tiny, C_TEXT)
        vx += vw + 20

    img.save(os.path.join(OUT_DIR, '03_安全与可回溯.png'))
    print("✅ 03_安全与可回溯.png  %dx%d" % (W, H))


if __name__ == '__main__':
    draw_overview()
    draw_pipeline()
    draw_security()
    print()
    print("输出目录:", OUT_DIR)
    for f in sorted(os.listdir(OUT_DIR)):
        p = os.path.join(OUT_DIR, f)
        print("  %-30s %6.1f KB" % (f, os.path.getsize(p) / 1024))
