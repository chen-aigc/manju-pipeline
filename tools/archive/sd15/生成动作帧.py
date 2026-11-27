# -*- coding: utf-8 -*-
"""生成"动作结束帧"：同一角色的不同姿态，用作可灵首尾帧

用途：
    首帧 = 站立提灯（已有）
    尾帧 = 这个脚本生成的"低头"
    → 可灵在两帧之间插值，人物被锁死，同时有动作

保证人物一致的关键：
    · 同一个 hanfuSong LoRA
    · 同一个角色参考图
    · 同一个 seed（只用骨架区分姿态）
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image, ImageDraw

HERE = r'D:\deepseek文件区\manju'
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(HERE, 'tools'))

import SD15完整管线 as P

HOST = P.HOST
OUT = os.path.join(HERE, '_动作帧')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_lib2')
os.makedirs(OUT, exist_ok=True)

W, H = 512, 768

# 全身骨架（站立），头顶位置可调 -> 表现低头
def full_body_pose(cx=0.5, top=0.14, bottom=0.94, head_drop=0.0,
                   shoulder_tilt=0.0, w=W, h=H):
    """生成全身骨架

    head_drop     ：头部中心下移量（0=正常，0.02=低头）
    shoulder_tilt ：肩膀倾斜（-0.01=左低右高）
    """
    span = bottom - top
    head_y = top + span * 0.06 + head_drop
    neck_y = top + span * 0.15 + head_drop * 0.6
    sh_y = top + span * 0.19
    hip_y = top + span * 0.52
    knee_y = top + span * 0.73
    ankle_y = bottom - span * 0.02

    sh_dx = 0.075
    hip_dx = 0.055
    foot_dx = 0.045

    pts = [None] * 18
    pts[0] = (cx, head_y)                      # 鼻子
    pts[1] = (cx, neck_y)                      # 脖子
    pts[2] = (cx - sh_dx, sh_y + shoulder_tilt)
    pts[3] = (cx - sh_dx * 1.05, sh_y + span * 0.20 + shoulder_tilt)
    pts[4] = (cx - sh_dx * 1.10, hip_y - span * 0.06)
    pts[5] = (cx + sh_dx, sh_y - shoulder_tilt)
    pts[6] = (cx + sh_dx * 1.05, sh_y + span * 0.20 - shoulder_tilt)
    pts[7] = (cx + sh_dx * 1.10, hip_y - span * 0.06)
    pts[8] = (cx - hip_dx, hip_y)
    pts[9] = (cx - hip_dx * 1.05, knee_y)
    pts[10] = (cx - foot_dx, ankle_y)
    pts[11] = (cx + hip_dx, hip_y)
    pts[12] = (cx + hip_dx * 1.05, knee_y)
    pts[13] = (cx + foot_dx, ankle_y)
    # 五官跟着头一起下移
    pts[14] = (cx - 0.018, head_y - span * 0.005)
    pts[15] = (cx + 0.018, head_y - span * 0.005)
    pts[16] = (cx - 0.035, head_y)
    pts[17] = (cx + 0.035, head_y)
    return pts, w, h


FULL_LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
              (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
              (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]


def draw_pose(pts, w, h, out_path, stick=8, radius=5):
    im = Image.new('RGB', (w, h), (0, 0, 0))
    d = ImageDraw.Draw(im)
    px = [(None if p is None else (int(p[0] * w), int(p[1] * h))) for p in pts]
    for a, b in FULL_LIMBS:
        if px[a] is None or px[b] is None:
            continue
        d.line([px[a], px[b]], fill=P.COLORS[b], width=stick)
    for i, p in enumerate(px):
        if p is None:
            continue
        d.ellipse([p[0]-radius, p[1]-radius, p[0]+radius, p[1]+radius],
                  fill=P.COLORS[i])
    im.save(out_path)
    return out_path


NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, japanese kimono, "
       "deformed face, bad eyes, blurry, "
       "(pants:1.3), (trousers:1.3), (jeans:1.3), (sneakers:1.4), "
       "(modern clothes:1.3), (sitting:1.3), (seated:1.3)")

POS = ("masterpiece, best quality, anime style, "
       "1boy, solo, black spiky hair, jade green hanfu, long robe, cloth sash, "
       "standing, full body, (head slightly down:1.2), lowered eyes, "
       "holding an oil lantern in left hand at waist level, "
       "ancient chinese room, wooden beams, paper window, warm lamplight, "
       "detailed face, serene expression")


def upload(src, name):
    return P.upload_file(src, name)['name']


if __name__ == '__main__':
    print('=' * 74)
    print('生成本地动作结束帧（低头版）')
    print('=' * 74)

    # 参考图：林越全身
    ref_path = os.path.join(LIB, '林越', '02_front_full.png')
    if not os.path.exists(ref_path):
        ref_path = os.path.join(LIB, '林越', '01_front_half.png')
    ref = upload(ref_path, 'ly_body.png')
    print('参考图:', os.path.basename(ref_path))

    # 三个版本：轻微低头 / 中等低头 / 明显低头
    variants = [
        ('A_微低头', 0.015),
        ('B_中低头', 0.028),
        ('C_深低头', 0.040),
    ]

    for tag, drop in variants:
        pts, w, h = full_body_pose(head_drop=drop)
        pp = os.path.join(OUT, 'pose_%s.png' % tag)
        draw_pose(pts, w, h, pp)
        pose_up = upload(pp, 'p_%s.png' % tag)

        # 同一个 seed，保证脸一致
        wf = P.build_wf(POS, NEG, 20261801, pose_name=pose_up,
                        ref_name=ref, ipa_w=0.72)
        p, info = P.run('E_%s' % tag, wf, OUT)
        if p:
            print('  %-10s %.0fs  (低头 %.3f)' % (tag, info, drop))
        else:
            print('  %-10s 失败: %s' % (tag, str(info)[:100]))

    print()
    print('输出:', OUT)
