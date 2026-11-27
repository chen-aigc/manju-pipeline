# -*- coding: utf-8 -*-
"""修 config.py：加 IMAGE_MODEL 开关、SDXL 尺寸、默认模型名"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\config.py'
t = io.open(P, encoding='utf-8').read()
o = t
log = []

# 1) SDXL_MODEL 默认值
old1 = 'SDXL_MODEL = env("SDXL_MODEL", "")                  # SDXL 底模文件名'
new1 = 'SDXL_MODEL = env("SDXL_MODEL", "animagine-xl-4.0.safetensors")   # SDXL 底模文件名'
if old1 in t:
    t = t.replace(old1, new1, 1)
    log.append('OK   SDXL_MODEL 默认值')
elif 'animagine-xl-4.0.safetensors' in t:
    log.append('SKIP SDXL_MODEL 已是新值')
else:
    log.append('SKIP SDXL_MODEL 未找到')

# 2) 插模型开关
anchor = new1
add = anchor + '''

# ---------- 画面模型开关 ----------
# sd15 : Counterfeit-V2.5，约 11 秒/张，风格细腻但构图服从弱
# sdxl : Animagine XL 4.0，约 28 秒/张，特写/空镜/双人强得多
#        ⚠ 必须以 --lowvram 启动 ComfyUI，否则加载模型时进程直接崩
IMAGE_MODEL = env("IMAGE_MODEL", "sd15")             # sd15 | sdxl
SDXL_DRAFT_W, SDXL_DRAFT_H = 768, 1344               # 9:16 附近，64 的倍数
SDXL_FINAL_W, SDXL_FINAL_H = 832, 1472
SDXL_STEPS = int(env("SDXL_STEPS", "26"))
SDXL_CFG = float(env("SDXL_CFG", "6.0"))'''
if 'IMAGE_MODEL = env(' not in t and anchor in t:
    t = t.replace(anchor, add, 1)
    log.append('OK   插入 IMAGE_MODEL / SDXL 尺寸')
else:
    log.append('SKIP 开关已存在或锚点不在')

# 3) image_gen_size 支持 sdxl
old3 = 'return IMAGE_GEN_SIZES.get(IMAGE_GEN_SIZE, (720, 1280))'
new3 = ('if IMAGE_MODEL == "sdxl":\n'
        '        return (SDXL_FINAL_W, SDXL_FINAL_H) if IMAGE_GEN_SIZE == "final" else (SDXL_DRAFT_W, SDXL_DRAFT_H)\n'
        '    return IMAGE_GEN_SIZES.get(IMAGE_GEN_SIZE, (720, 1280))')
if old3 in t and 'IMAGE_MODEL == "sdxl"' not in t:
    t = t.replace(old3, new3, 1)
    log.append('OK   image_gen_size 支持 sdxl')
else:
    log.append('SKIP image_gen_size 已是新逻辑或锚点不在')

if t != o:
    io.open(P, 'w', encoding='utf-8').write(t)

print('config 改动：')
for l in log:
    print(' ', l)
print()

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import manju.config as c
import manju.image_gen as ig
print('验证：')
print('  IMAGE_MODEL =', c.IMAGE_MODEL)
print('  SDXL_MODEL  =', c.SDXL_MODEL)
print('  尺寸(sd15)  =', c.image_gen_size())
print('  build_sdxl_workflow:', hasattr(ig, 'build_sdxl_workflow'))
wf = ig.build_sdxl_workflow()
print('  工作流节点:', sorted(wf.keys()))
print('  ckpt:', wf['4']['inputs']['ckpt_name'])
print('  尺寸:', wf['5']['inputs']['width'], 'x', wf['5']['inputs']['height'])
print('  steps/cfg:', wf['3']['inputs']['steps'], wf['3']['inputs']['cfg'])
