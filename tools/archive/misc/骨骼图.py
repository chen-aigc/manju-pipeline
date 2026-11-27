# -*- coding: utf-8 -*-
"""OpenPose 骨架图生成器（纯代码绘制，不依赖检测模型）

OpenPose 的 ControlNet 只认「彩色圆点 + 彩色线条」这种格式，
所以不需要 controlnet_aux / DWPose 模型，直接按标准配色画出来即可。

标准 18 点配色（BODY_25/COCO 通用）：
    0  鼻子       (255,   0,   0)
    1  脖子       (255, 85,   0)
    2  右肩       (255,170,   0)
    3  右肘       (255,255,   0)
    4  右腕       (170,255,   0)
    5  左肩       (85,255,   0)
    6  左肘       (0,255,   0)
    7  左腕       (0,255,85)
    8  右髋       (0,255,170)
    9  右膝       (0,255,255)
    10 右踝       (0,170,255)
    11 左髋       (0,85,255)
    12 左膝       (0,0,255)
    13 左踝       (85,0,255)
    14 右眼       (170,0,255)
    15 左眼       (255,0,255)
    16 右耳       (255,0,170)
    17 左耳       (255,0,85)
"""
import sys
import os
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding='utf-8')

# 18 点标准配色
COLORS = [
    (255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0),
    (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
    (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255),
    (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255),
    (255, 0, 170), (255, 0, 85),
]

# 骨架连线（OpenPose 标准）
LIMBS = [
    (1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
    (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
    (1, 0), (0, 14), (14, 16), (0, 15), (15, 17),
]

W, H = 832, 1216
STICK = 8       # 线段粗细
RADIUS = 5      # 关节半径


def _blank(w=W, h=H):
    im = Image.new('RGB', (w, h), (0, 0, 0))
    return im, ImageDraw.Draw(im)


def draw_pose(points, w=W, h=H, out_path=None, stick=STICK, radius=RADIUS):
    """points: 长度 18 的列表，每项 (x, y) 或 None（表示该点不可见）。

    坐标使用 0~1 的归一化值，函数内部换算成像素。
    """
    im, d = _blank(w, h)
    px = [(None if p is None else (int(p[0] * w), int(p[1] * h))) for p in points]

    # 先画线
    for a, b in LIMBS:
        if a >= len(px) or b >= len(px):
            continue
        pa, pb = px[a], px[b]
        if pa is None or pb is None:
            continue
        d.line([pa, pb], fill=COLORS[b], width=stick)

    # 再画关节
    for i, p in enumerate(px):
        if p is None or i >= len(COLORS):
            continue
        d.ellipse([p[0] - radius, p[1] - radius, p[0] + radius, p[1] + radius],
                  fill=COLORS[i])

    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        im.save(out_path)
    return im


# ---------- 预置姿态 ----------

def pose_wide_single(cx=0.5, top=0.18, bottom=0.92, scale=1.0, w=W, h=H):
    """单人全身站姿：远景 / 全身镜用

    cx    人站在横向的什么位置（0~1）
    top   头顶在纵向的位置
    bottom 脚底在纵向的位置
    """
    span = (bottom - top)
    head_y = top + span * 0.06
    neck_y = top + span * 0.15
    sh_y = top + span * 0.19
    hip_y = top + span * 0.52
    knee_y = top + span * 0.73
    ankle_y = bottom - span * 0.02
    sh_dx = 0.075 * scale
    hip_dx = 0.055 * scale
    foot_dx = 0.045 * scale

    pts = [None] * 18
    pts[0] = (cx, head_y)                       # 鼻子
    pts[1] = (cx, neck_y)                       # 脖子
    pts[2] = (cx - sh_dx, sh_y)                 # 右肩（画面左）
    pts[3] = (cx - sh_dx * 1.05, sh_y + span * 0.20)
    pts[4] = (cx - sh_dx * 1.10, hip_y - span * 0.06)
    pts[5] = (cx + sh_dx, sh_y)                 # 左肩（画面右）
    pts[6] = (cx + sh_dx * 1.05, sh_y + span * 0.20)
    pts[7] = (cx + sh_dx * 1.10, hip_y - span * 0.06)
    pts[8] = (cx - hip_dx, hip_y)               # 右髋
    pts[9] = (cx - hip_dx * 1.05, knee_y)
    pts[10] = (cx - foot_dx, ankle_y)           # 右踝
    pts[11] = (cx + hip_dx, hip_y)              # 左髋
    pts[12] = (cx + hip_dx * 1.05, knee_y)
    pts[13] = (cx + foot_dx, ankle_y)           # 左踝
    pts[14] = (cx - 0.018, head_y - span * 0.005)
    pts[15] = (cx + 0.018, head_y - span * 0.005)
    pts[16] = (cx - 0.035, head_y)
    pts[17] = (cx + 0.035, head_y)
    return pts, w, h


def pose_medium_single(cx=0.5, top=0.20, radius_y=0.26, w=W, h=H):
    """单人半身（胸像）站姿：中景 / 近景用"""
    head_y = top
    neck_y = top + radius_y * 0.30
    sh_y = top + radius_y * 0.45
    hip_y = top + radius_y * 1.6
    sh_dx = 0.075
    hip_dx = 0.055
    pts = [None] * 18
    pts[0] = (cx, head_y)
    pts[1] = (cx, neck_y)
    pts[2] = (cx - sh_dx, sh_y)
    pts[3] = (cx - sh_dx * 1.05, sh_y + radius_y * 0.55)
    pts[4] = (cx - sh_dx * 1.10, sh_y + radius_y * 0.95)
    pts[5] = (cx + sh_dx, sh_y)
    pts[6] = (cx + sh_dx * 1.05, sh_y + radius_y * 0.55)
    pts[7] = (cx + sh_dx * 1.10, sh_y + radius_y * 0.95)
    pts[8] = (cx - hip_dx, hip_y)
    pts[11] = (cx + hip_dx, hip_y)
    pts[14] = (cx - 0.018, head_y - radius_y * 0.02)
    pts[15] = (cx + 0.018, head_y - radius_y * 0.02)
    pts[16] = (cx - 0.035, head_y)
    pts[17] = (cx + 0.035, head_y)
    return pts, w, h


def pose_two_people(w=W, h=H, gap=0.22):
    """双人并排站姿（远景）"""
    pts_list = []
    for cx in (0.5 - gap / 2, 0.5 + gap / 2):
        scales = 0.95 if cx < 0.5 else 1.0     # 左略小，制造空间层次
        pts, _, _ = pose_wide_single(cx=cx, top=0.20, bottom=0.90, scale=scales,
                                     w=w, h=h)
        pts_list.append(pts)
    return pts_list, w, h


def draw_two_poses(pts_list, w=W, h=H, out_path=None):
    im, d = _blank(w, h)
    for points in pts_list:
        px = [(None if p is None else (int(p[0] * w), int(p[1] * h))) for p in points]
        for a, b in LIMBS:
            if a >= len(px) or b >= len(px):
                continue
            pa, pb = px[a], px[b]
            if pa is None or pb is None:
                continue
            d.line([pa, pb], fill=COLORS[b], width=STICK)
        for i, p in enumerate(px):
            if p is None or i >= len(COLORS):
                continue
            d.ellipse([p[0] - RADIUS, p[1] - RADIUS,
                       p[0] + RADIUS, p[1] + RADIUS], fill=COLORS[i])
    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        im.save(out_path)
    return im


if __name__ == '__main__':
    OUT = r'D:\deepseek文件区\manju\_骨骼图'
    os.makedirs(OUT, exist_ok=True)

    tests = [
        ('wide_single', pose_wide_single()),
        ('wide_single_left', pose_wide_single(cx=0.3)),
        ('wide_single_right', pose_wide_single(cx=0.7)),
        ('medium_single', pose_medium_single()),
    ]
    for name, (pts, w, h) in tests:
        draw_pose(pts, w, h, os.path.join(OUT, name + '.png'))
        print('  ', name)

    pts2, w, h = pose_two_people()
    draw_two_poses(pts2, w, h, os.path.join(OUT, 'two_people.png'))
    print('   two_people')
    print()
    print('输出:', OUT)
