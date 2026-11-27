# -*- coding: utf-8 -*-
"""对 image_gen.py 应用补丁 A（现代家具）与 B（男性特征）"""
import sys
import io

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(P, encoding='utf-8').read()
orig = t
log = []


def rep(old, new, tag):
    global t
    if old not in t:
        log.append('SKIP  %s（未找到）' % tag)
        return
    t = t.replace(old, new, 1)
    log.append('OK    %s' % tag)


# ---- 补丁 A：现代家具负面词（全局）----
rep(
    '    extra_neg += (", japanese room, tatami, shoji screen, sliding paper door, "\n'
    '                  "japanese interior, modern room, hotel room, apartment, "\n'
    '                  "wallpaper, glass window, ceiling lamp, chandelier, "\n'
    '                  "air conditioner, sofa, bed, tiled floor, western furniture")',
    '    extra_neg += (", japanese room, tatami, shoji screen, sliding paper door, "\n'
    '                  "japanese interior, modern room, hotel room, apartment, "\n'
    '                  "wallpaper, glass window, ceiling lamp, chandelier, "\n'
    '                  "air conditioner, sofa, bed, bed frame, mattress, pillow, "\n'
    '                  "cushion, rug, carpet, bathtub, sink, washbasin, faucet, "\n'
    '                  "mirror cabinet, plush toy, doll, metal chair legs, "\n'
    '                  "plastic chair, tiled floor, modern furniture, western furniture")',
    'A. 现代家具负面词')

# ---- 补丁 A2：死物构图 + 素板地面 ----
rep('"死物": "object close-up, still life, shallow depth",',
    '"死物": "object close-up, props only, shallow depth, bare wooden floor",',
    'A2. 死物构图去掉 still life')

rep('parts.append("ancient chinese architecture, stone ruins, "\n'
    '                     "weathered mud walls, hanfu era setting")',
    'parts.append("ancient chinese architecture, stone ruins, "\n'
    '                     "weathered mud walls, bare plank floor, hanfu era setting")',
    'A3. 空镜加素板地面')

# ---- 补丁 B：林越男性特征 ----
OLD_LY = ("    \"林越\": (\"(black hair:1.5), (spiky hair:1.2), 1boy, \"\n"
          "             \"light jade green chinese hanfu robe, white inner collar, \"\n"
          "             \"slender build, sharp eyes, young man\"),")
NEW_LY = ("    \"林越\": (\"(male:1.4), (black hair:1.5), (spiky hair:1.2), 1boy, \"\n"
          "             \"masculine jaw, adam-s apple, flat chest, \"\n"
          "             \"light jade green chinese hanfu robe, white inner collar, \"\n"
          "             \"slender build, sharp eyes, young man\"),")
rep(OLD_LY, NEW_LY, 'B. 林越加入男性特征')

rep('"林越":     "1boy black spiky hair jade green hanfu",',
    '"林越":     "(male:1.3) 1boy black spiky hair jade green hanfu",',
    'B2. 双人版林越加 male 权重')

# ---- 补丁 B3：含男性角色时的女性负面词 ----
rep('    # 双人镜头要把"多人"类负面词撤掉，否则模型被迫只画一个人',
    '    # 有男性角色时，必须把"女性化"压死 ——\n'
    '    # Counterfeit 底模默认把 1boy 画成柔美少女（#13/#16/#34 都是这么崩的）。\n'
    '    if any(str(c).strip() in MALE_SET for c in chars):\n'
    '        extra_neg += (", (female:1.4), (2girls:1.4), (girl:1.3), "\n'
    '                      "feminine face, long eyelashes, breasts, makeup, "\n'
    '                      "delicate jaw, androgynous")\n'
    '\n'
    '    # 双人镜头要把"多人"类负面词撤掉，否则模型被迫只画一个人',
    'B3. 男性角色的女性负面词')

if t == orig:
    print('没有任何改动')
else:
    io.open(P, 'w', encoding='utf-8').write(t)
    print('已写入，长度 %d -> %d' % (len(orig), len(t)))
print()
for l in log:
    print(' ', l)
