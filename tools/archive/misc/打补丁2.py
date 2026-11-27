# -*- coding: utf-8 -*-
"""补丁 C：特写用「头肩肖像」外观；补丁 D：床/沙发加重权重"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
orig = t
log = []


def rep(old, new, tag):
    global t
    if old not in t:
        log.append('SKIP  %s' % tag)
        return
    t = t.replace(old, new, 1)
    log.append('OK    %s' % tag)


# ---- 新增：特写专用「头肩」外观表 ----
rep('MALE_SET = {"林越", "老者", "家丁甲"}',
    'MALE_SET = {"林越", "老者", "家丁甲"}\n'
    '\n'
    '# 特写专用：只留脸/发/性别，不写服装。\n'
    '# 写全身汉服时 SD 会忍不住画全身，特写就变成中景（#2/#13/#16/#38 都是这么废的）。\n'
    'CHAR_FACE = {\n'
    '    "林越":   "(male:1.4) 1boy black spiky hair, sharp eyes",\n'
    '    "月白":   "1girl brown hair, gentle brown eyes, soft round face",\n'
    '    "老者":   "1old man white hair, long beard, piercing eyes",\n'
    '    "林越妻子": "1girl long black hair, arrogant eyes",\n'
    '    "家丁甲": "1man brown hair",\n'
    '}',
    'C1. 新增 CHAR_FACE 表')

# ---- 特写/近景：用 CHAR_FACE 替代全身外观 ----
rep('    if char_count >= 2:\n'
    '        def _c2p(n):',
    '    # 特写/近景：换成头肩外观，避免被画成中景全身\n'
    '    _is_face_shot = st0 in ("特写", "近景") and char_count == 1\n'
    '    if _is_face_shot:\n'
    '        _fn = str(chars[0]).strip()\n'
    '        look = CHAR_FACE.get(_fn, character_look(chars[:1], limit=10))\n'
    '    elif char_count >= 2:\n'
    '        def _c2p(n):',
    'C2. 特写改用头肩外观')

# ---- 头像构图词加强 ----
rep('"特写": "face only, cropped at shoulders, detailed eyes, extreme close-up",',
    '"特写": "(headshot:1.4), portrait, face only, cropped at shoulders, detailed eyes",',
    'C3. 特写构图词加强')

# ---- 床/沙发加权重 ----
rep('    _neg_items.append((3, "japanese room, tatami, shoji screen, modern room, "\n'
    '                          "wallpaper, glass window, ceiling lamp, "\n'
    '                          "bed, mattress, pillow, bathtub, sink, washbasin, "\n'
    '                          "sofa, cushion, rug, plush toy, tiled floor, "\n'
    '                          "modern furniture, western furniture"))',
    '    _neg_items.append((3, "(bed:1.7), (mattress:1.6), (sofa:1.6), "  \n'
    '                          "japanese room, tatami, shoji screen, modern room, "\n'
    '                          "wallpaper, glass window, ceiling lamp, "\n'
    '                          "pillow, bathtub, sink, washbasin, "\n'
    '                          "cushion, rug, plush toy, tiled floor, "\n'
    '                          "modern furniture, western furniture"))',
    'D1. 床/沙发加权重')

if t == orig:
    print('没有任何改动')
else:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入 %d -> %d' % (len(orig), len(t)))
print()
for l in log:
    print(' ', l)
