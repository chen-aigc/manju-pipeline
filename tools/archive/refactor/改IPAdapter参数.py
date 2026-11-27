# -*- coding: utf-8 -*-
"""修 IP-Adapter 两个参数：
   ① 降低权重：单人 0.75 → 0.55，双人 0.70 → 0.50
   ② 缩短生效区间：end_at 1.0 → 0.65（前期锁脸，后期让提示词接管构图/场景）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

CFG = r'D:\deepseek文件区\manju\src\manju\config.py'
IMG = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
log = []

# ---------- config：权重与 end_at ----------
c = io.open(CFG, encoding='utf-8').read()
c0 = c
c = c.replace(
    'SDXL_IPADAPTER_WEIGHT = float(env("SDXL_IPADAPTER_WEIGHT", "0.75"))',
    'SDXL_IPADAPTER_WEIGHT = float(env("SDXL_IPADAPTER_WEIGHT", "0.55"))   # 单人镜；过高会把"定妆照构图"也搬进画面\n'
    'SDXL_IPADAPTER_WEIGHT_PAIR = float(env("SDXL_IPADAPTER_WEIGHT_PAIR", "0.50"))\n'
    '# 生效区间：end_at 提前结束，让提示词的场景/构图有机会接管\n'
    '#   实测 1.0 时参考图构图（人物居中、背景空白）会污染整张图\n'
    'SDXL_IPADAPTER_END_AT = float(env("SDXL_IPADAPTER_END_AT", "0.65"))')
if c != c0:
    log.append('OK   config: 权重 0.55/0.50，end_at 0.65')
else:
    log.append('SKIP config: 无变化（可能已是新值）')
io.open(CFG, 'w', encoding='utf-8').write(c)

# ---------- image_gen：使用新参数 ----------
t = io.open(IMG, encoding='utf-8').read()
t0 = t

# 单人
t = t.replace('''                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "combine_embeds": "concat",
                                   "start_at": 0.0, "end_at": 1.0,
                                   "embeds_scaling": "V only",''',
'''                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "combine_embeds": "concat",
                                   "start_at": 0.0,
                                   "end_at": float(getattr(
                                       config, "SDXL_IPADAPTER_END_AT", 0.65)),
                                   "embeds_scaling": "V only",''')

# 双人（Batch）
t = t.replace('''                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "start_at": 0.0, "end_at": 1.0,
                                   "embeds_scaling": "V only",
                                   "encode_batch_size": 2,''',
'''                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "start_at": 0.0,
                                   "end_at": float(getattr(
                                       config, "SDXL_IPADAPTER_END_AT", 0.65)),
                                   "embeds_scaling": "V only",
                                   "encode_batch_size": 2,''')

if t != t0:
    io.open(IMG, 'w', encoding='utf-8').write(t)
    log.append('OK   image_gen: IPAdapterAdvanced / IPAdapterBatch 使用 end_at')
else:
    log.append('SKIP image_gen: 无变化')

print('\n'.join(log))

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import manju.config as cc
import manju.image_gen as ig

wf = ig.build_sdxl_workflow(ref_image='ref_月白.png')
print()
print('单人镜 IPAdapterAdvanced:')
for k in ('weight', 'start_at', 'end_at'):
    print('   %-10s %s' % (k, wf['13']['inputs'][k]))
