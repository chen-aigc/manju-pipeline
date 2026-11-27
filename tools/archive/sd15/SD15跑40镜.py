# -*- coding: utf-8 -*-
"""SD1.5 全量 40 镜：LoRA + ControlNet + IP-Adapter

按剧本每镜的 shot_type 自动生成骨架、自动选角色参考图。
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

HERE = r'D:\deepseek文件区\manju'
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(HERE, 'tools'))

from manju.headlock.profile import get_profile
from manju import image_gen
import SD15完整管线 as P

HOST = P.HOST
OUT = os.path.join(HERE, '_SD15_40镜')
META = os.path.join(OUT, '_meta.json')
WORK = os.path.join(HERE, '_SD15_骨架40')
SCRIPT = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'script_优化版2.json')
CHARS = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768

# 角色参考图（SD1.5 版 IP-Adapter 用）
REF_FILES = {
    '月白': os.path.join(CHARS, '月白_2.png'),
    '林越': os.path.join(CHARS, '林越_2.png'),
}


def two_people_poses(npc=2, w=W, h=H):
    """双人：左右各一个骨架"""
    prof = get_profile('中景', 2)
    left_pts, _ = P.pose_for_shot('中景', 1)
    # 手工构左右两人
    out = []
    for cx, scale in ((0.33, 0.85), (0.67, 1.0)):
        p2 = dict(prof)
        p2['cx'] = cx
        p2['cy'] = prof['cy']
        # 复用 pose_for_shot 的比例计算
        head_h = prof['size'] * scale
        body_h = head_h * 7.0
        top = prof['cy'] - head_h * 0.5
        bottom = min(1.0, top + body_h)
        span = bottom - top
        head_y = top + span * 0.06
        neck_y = top + span * 0.13
        sh_y = top + span * 0.17
        hip_y = top + span * 0.48
        knee_y = top + span * 0.71
        ankle_y = bottom - span * 0.02
        sh_dx = head_h * 0.85
        hip_dx = head_h * 0.62
        elbow_dx = head_h * 0.95
        foot_dx = head_h * 0.50
        pts = [None] * 18
        pts[0] = (cx, head_y)
        pts[1] = (cx, neck_y)
        pts[2] = (cx - sh_dx, sh_y)
        pts[3] = (cx - elbow_dx, sh_y + span * 0.18)
        pts[4] = (cx - elbow_dx * 1.05, hip_y - span * 0.04)
        pts[5] = (cx + sh_dx, sh_y)
        pts[6] = (cx + elbow_dx, sh_y + span * 0.18)
        pts[7] = (cx + elbow_dx * 1.05, hip_y - span * 0.04)
        pts[8] = (cx - hip_dx, hip_y)
        pts[9] = (cx - hip_dx * 1.05, knee_y)
        pts[10] = (cx - foot_dx, ankle_y)
        pts[11] = (cx + hip_dx, hip_y)
        pts[12] = (cx + hip_dx * 1.05, knee_y)
        pts[13] = (cx + foot_dx, ankle_y)
        pts[14] = (cx - head_h * 0.12, head_y - head_h * 0.02)
        pts[15] = (cx + head_h * 0.12, head_y - head_h * 0.02)
        pts[16] = (cx - head_h * 0.28, head_y)
        pts[17] = (cx + head_h * 0.28, head_y)
        out.append(pts)
    return out


def draw_two(pts_list, w, h, out_path):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (w, h), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for pts in pts_list:
        px = [(None if p is None else (int(p[0] * w), int(p[1] * h))) for p in pts]
        for a, b in P.FULL_LIMBS:
            if px[a] is None or px[b] is None:
                continue
            d.line([px[a], px[b]], fill=P.COLORS[b], width=8)
        for i, p in enumerate(px):
            if p is None:
                continue
            d.ellipse([p[0]-5, p[1]-5, p[0]+5, p[1]+5], fill=P.COLORS[i])
    im.save(out_path)
    return out_path


NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, modern clothes, japanese kimono, "
       "deformed face, bad eyes, blurry")

CHAR_DESC = {
    '月白': "1girl, solo, brown hair, low ponytail, beige hanfu, cross-collar robe",
    '林越': "1boy, solo, black spiky hair, jade green hanfu, white inner collar",
}


def main():
    shots = json.load(open(SCRIPT, encoding='utf-8'))['shots']

    # 上传角色参考图
    up = {}
    for cname, p in REF_FILES.items():
        if os.path.exists(p):
            up[cname] = P.upload_file(p, 'ref15_%s.png' % cname)['name']
    print('角色参考图:', list(up.keys()))

    done, failed = 0, []
    t_all = time.time()
    print('=' * 76)
    print('SD1.5 全量 40 镜')
    print('=' * 76)

    for s in shots:
        idx = s['index']
        st = s['shot_type']
        chars = [str(c).strip() for c in (s.get('characters') or [])]

        # 空镜/死物：无人物
        if st in ('空镜', '死物') or not chars:
            prof = get_profile(st, 1)
            if prof['size'] <= 0:
                # 纯空镜：不挂 ControlNet、不挂 IP-Adapter
                pos = (image_gen.STYLE_PREFIX if hasattr(image_gen, 'STYLE_PREFIX')
                       else "masterpiece, best quality, anime style")
                pos += ", ancient chinese courtyard at night, wooden gate, " \
                       "snow covered ground, warm lantern light, no people, 2d anime"
                wf = P.build_wf(pos, NEG, 20261401, pose_name=None, ref_name=None)
                p, info = P.run('s%02d' % idx, wf, OUT)
                if p:
                    print('#%-2d %-6s 空镜 OK %.0fs' % (idx, st, info)); done += 1
                else:
                    print('#%-2d 空镜 FAIL %s' % (idx, str(info)[:80])); failed.append(idx)
                continue

        # 人物镜
        npc = len(chars)
        main_char = chars[0] if chars[0] in up else (chars[-1] if chars[-1] in up else None)
        if not main_char:
            print('#%-2d 无可用参考图，跳过' % idx)
            failed.append(idx)
            continue

        if npc >= 2:
            poses = two_people_poses()
            pose_path = os.path.join(WORK, 's%02d.png' % idx)
            draw_two(poses, W, H, pose_path)
            subj = "2people, one male one female, " + CHAR_DESC.get(chars[0], '') + ", and a second person"
        else:
            res = P.pose_for_shot(st, 1)
            if not res:
                failed.append(idx); continue
            pts, prof = res
            pose_path = os.path.join(WORK, 's%02d.png' % idx)
            P.draw_pose(pts, W, H, pose_path)
            subj = CHAR_DESC.get(main_char, '')

        pose_up = P.upload_file(pose_path, 'p15_%02d.png' % idx)['name']

        pos = ("masterpiece, best quality, anime style, " + subj +
               ", ancient chinese room, mud walls, wooden beams, paper window, "
               "warm lamplight, detailed face")
        wf = P.build_wf(pos, NEG, 20261401 + idx, pose_name=pose_up,
                        ref_name=up[main_char], ipa_w=0.72)
        p, info = P.run('s%02d' % idx, wf, OUT)
        if p:
            print('#%-2d %-6s %-4s %-6s OK %.0fs' % (idx, st, npc, main_char, info))
            done += 1
        else:
            print('#%-2d %-6s FAIL %s' % (idx, st, str(info)[:80]))
            failed.append(idx)

    print()
    print('=' * 76)
    print('完成 %d / 40   用时 %.1f 分钟' % (done, (time.time() - t_all) / 60))
    if failed:
        print('失败:', failed)
    print('输出:', OUT)


if __name__ == '__main__':
    main()
