# -*- coding: utf-8 -*-
"""用新角色库跑 10 镜验证

关键改进：按镜头类型选参考图
    远景/全身镜  → 02_front_full（全身参考）
    近景/特写    → 07_closeup
    其他         → 01_front_half
    → 参考图的构图和镜头一致，IP-Adapter 才不会把"坐姿"带进来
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
import SD15完整管线 as P

HOST = P.HOST
OUT = os.path.join(HERE, '_镜头验证_10镜')
WORK = os.path.join(HERE, '_新库骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_lib2')
SCRIPT = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'script_优化版2.json')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768

# 镜头类型 → (参考图, 构图词)
REF_BY_SHOT = {
    "远景": ("02_front_full.png", "(full body:1.3), character small in frame, wide shot"),
    "中景": ("01_front_half.png", "(medium shot:1.3), (waist up:1.2)"),
    "近景": ("01_front_half.png", "(medium close-up:1.3), (chest up:1.2)"),
    "特写": ("07_closeup.png", "(close-up portrait:1.3), (head and shoulders:1.2)"),
    "过肩": ("01_front_half.png", "(over the shoulder shot:1.2), (medium shot:1.2)"),
}

CHAR_DESC = {
    '月白': "1girl, solo, brown hair, low ponytail, beige hanfu, long robe, cloth sash",
    '林越': "1boy, solo, black spiky hair, jade green hanfu, long robe, cloth sash",
}

NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, japanese kimono, "
       "deformed face, bad eyes, blurry, "
       "(pants:1.3), (trousers:1.3), (jeans:1.3), (sneakers:1.4), "
       "(modern clothes:1.3), (sitting:1.3), (seated:1.3)")

# 取 10 个有代表性的镜头（各种类型都有）
TARGETS = [1, 2, 3, 6, 9, 14, 20, 23, 30, 34]


def upload(src, name):
    return P.upload_file(src, name)['name']


def main():
    shots = json.load(open(SCRIPT, encoding='utf-8'))['shots']
    info = {s['index']: s for s in shots}

    # 预上传所有参考图
    refs_up = {}
    for cname in ('月白', '林越'):
        cdir = os.path.join(LIB, cname)
        for f in os.listdir(cdir):
            if f.endswith('.png') and not f.startswith('_'):
                refs_up[(cname, f)] = upload(os.path.join(cdir, f),
                                             'lib_%s_%s' % (cname, f))
    print('已上传参考图 %d 张' % len(refs_up))
    print()

    print('=' * 74)
    print('新角色库 · 10 镜验证')
    print('=' * 74)

    ok, fail = 0, []
    for idx in TARGETS:
        s = info[idx]
        st = s['shot_type']
        chars = [str(c).strip() for c in (s.get('characters') or [])]

        # 空镜
        if st in ('空镜', '死物') or not chars:
            pos = ("masterpiece, best quality, anime style, "
                   "ancient chinese courtyard at night, wooden gate, "
                   "snow covered ground, warm lantern light, no people, 2d anime")
            wf = P.build_wf(pos, NEG, 20261701, pose_name=None, ref_name=None)
            p, r = P.run('n%02d' % idx, wf, OUT)
            if p:
                print('#%-2d 空镜       OK %.0fs' % (idx, r)); ok += 1
            else:
                print('#%-2d 空镜  FAIL %s' % (idx, str(r)[:70])); fail.append(idx)
            continue

        cname = chars[0] if chars[0] in CHAR_DESC else chars[-1]

        # 选参考图 + 构图词（按镜头类型）
        ref_file, comp_words = REF_BY_SHOT.get(
            st, ('01_front_half.png', '(medium shot:1.3)'))
        key = (cname, ref_file)
        if key not in refs_up:
            key = (cname, '01_front_half.png')
        ref = refs_up.get(key)

        # 骨架
        if len(chars) >= 2:
            from SD15跑40镜 import two_people_poses, draw_two
            poses = two_people_poses()
            pp = os.path.join(WORK, 's%02d.png' % idx)
            draw_two(poses, W, H, pp)
            subj = "2people, " + CHAR_DESC[cname] + ", and a second person"
        else:
            res = P.pose_for_shot(st, 1)
            if not res:
                fail.append(idx); continue
            pts, prof = res
            pp = os.path.join(WORK, 's%02d.png' % idx)
            P.draw_pose(pts, W, H, pp)
            subj = CHAR_DESC[cname]

        pose_up = upload(pp, 'np_%02d.png' % idx)

        # 构图词 + 镜头光学 + 站立约束
        lens = P.lens_for_shot(st)
        pos = ("masterpiece, best quality, anime style, " + subj +
               ", " + comp_words + ", " + lens + ", (standing:1.2), "
               "ancient chinese room, wooden beams, paper window, "
               "warm lamplight, detailed face")

        wf = P.build_wf(pos, NEG, 20261701 + idx, pose_name=pose_up,
                        ref_name=ref, ipa_w=0.70)
        p, r = P.run('n%02d' % idx, wf, OUT)
        if p:
            print('#%-2d %-6s %-4s %-8s OK %.0fs' % (idx, st, len(chars), ref_file[:8], r))
            ok += 1
        else:
            print('#%-2d %-6s FAIL %s' % (idx, st, str(r)[:70]))
            fail.append(idx)

    print()
    print('=' * 74)
    print('完成 %d/%d' % (ok, len(TARGETS)))
    if fail:
        print('失败:', fail)
    print('输出:', OUT)


if __name__ == '__main__':
    main()
