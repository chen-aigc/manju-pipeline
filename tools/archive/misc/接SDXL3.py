# -*- coding: utf-8 -*-
"""补 config.py 的 IMAGE_MODEL 开关（修正锚点误判）"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\config.py'
t = io.open(P, encoding='utf-8').read()
o = t

MARK = 'IMAGE_MODEL = env("IMAGE_MODEL", "sd15")'

block = '''
# ---------- 画面模型开关 ----------
# sd15 : Counterfeit-V2.5，约 11 秒/张，风格细腻但构图服从弱
# sdxl : Animagine XL 4.0，约 28 秒/张，特写/空镜/双人强得多
#        ⚠ 必须以 --lowvram 启动 ComfyUI，否则加载模型时进程直接崩
IMAGE_MODEL = env("IMAGE_MODEL", "sd15")             # sd15 | sdxl
SDXL_DRAFT_W, SDXL_DRAFT_H = 768, 1344               # 9:16 附近，64 的倍数
SDXL_FINAL_W, SDXL_FINAL_H = 832, 1472
SDXL_STEPS = int(env("SDXL_STEPS", "26"))
SDXL_CFG = float(env("SDXL_CFG", "6.0"))
'''

if MARK in t:
    print('已存在，不需要插入')
else:
    anchor = 'SDXL_MODEL = env("SDXL_MODEL", "animagine-xl-4.0.safetensors")'
    # 实际那行后面带注释，用前缀定位
    idx = t.find(anchor)
    if idx < 0:
        print('找不到 SDXL_MODEL 行')
    else:
        end = t.find('\n', idx)
        t = t[:end + 1] + block + t[end + 1:]
        io.open(P, 'w', encoding='utf-8').write(t)
        print('已插入 IMAGE_MODEL 开关，长度 %d -> %d' % (len(o), len(t)))

print()
sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import manju.config as c
import manju.image_gen as ig

print('验证：')
print('  IMAGE_MODEL        =', c.IMAGE_MODEL)
print('  SDXL_MODEL         =', c.SDXL_MODEL)
print('  SDXL 尺寸          =', c.SDXL_DRAFT_W, 'x', c.SDXL_DRAFT_H)
print('  当前 image_gen_size =', c.image_gen_size())
print('  build_sdxl_workflow:', hasattr(ig, 'build_sdxl_workflow'))
wf = ig.build_sdxl_workflow()
print('  SDXL 工作流 ckpt   =', wf['4']['inputs']['ckpt_name'])
print('  SDXL 工作流尺寸    =', wf['5']['inputs']['width'], 'x', wf['5']['inputs']['height'])
print('  steps/cfg          =', wf['3']['inputs']['steps'], wf['3']['inputs']['cfg'])
print('  _max_words()       =', ig._max_words())
