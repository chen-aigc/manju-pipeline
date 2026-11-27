# -*- coding: utf-8 -*-
"""完整版 IP-Adapter：
   单人镜 → IPAdapterAdvanced（1 张参考图）
   双人镜 → ImageBatch 合成两张参考图 → IPAdapterBatch
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

IMG = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
t = io.open(IMG, encoding='utf-8').read()
o = t
log = []

# 1) 签名：ref_image 改成支持 str 或 list
old_sig = 'def build_sdxl_workflow(ckpt=None, ref_image=None):'
new_sig = 'def build_sdxl_workflow(ckpt=None, ref_image=None):'
# 保持不变，只是 ref_image 可以是 list

# 2) 替换 IP-Adapter 构造段
old_block = '''    model_ref = ["4", 0]
    if ref_image:
        # IP-Adapter SDXL：模型 → 参考图 → 融合，再进 KSampler
        wf["10"] = {"class_type": "IPAdapterModelLoader",
                    "inputs": {"ipadapter_file": getattr(
                        config, "SDXL_IPADAPTER",
                        "ip-adapter-plus_sdxl_vit-h.safetensors")}}
        wf["11"] = {"class_type": "CLIPVisionLoader",
                    "inputs": {"clip_name": getattr(
                        config, "SDXL_CLIP_VISION",
                        "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors")}}
        wf["12"] = {"class_type": "LoadImage",
                    "inputs": {"image": ref_image, "upload": "image"}}
        wf["13"] = {"class_type": "IPAdapterAdvanced",
                    "inputs": {"weight": float(getattr(
                                    config, "SDXL_IPADAPTER_WEIGHT", 0.75)),
                               "weight_type": "linear",
                               "combine_embeds": "concat",
                               "start_at": 0.0, "end_at": 1.0,
                               "embeds_scaling": "V only",
                               "model": ["4", 0],
                               "ipadapter": ["10", 0],
                               "image": ["12", 0],
                               "clip_vision": ["11", 0]}}
        model_ref = ["13", 0]'''

new_block = '''    model_ref = ["4", 0]
    refs = []
    if isinstance(ref_image, (list, tuple)):
        refs = [r for r in ref_image if r]
    elif ref_image:
        refs = [ref_image]

    if refs:
        # IP-Adapter SDXL：模型 → 参考图 → 融合，再进 KSampler
        wf["10"] = {"class_type": "IPAdapterModelLoader",
                    "inputs": {"ipadapter_file": getattr(
                        config, "SDXL_IPADAPTER",
                        "ip-adapter-plus_sdxl_vit-h.safetensors")}}
        wf["11"] = {"class_type": "CLIPVisionLoader",
                    "inputs": {"clip_name": getattr(
                        config, "SDXL_CLIP_VISION",
                        "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors")}}

        # 逐个加载参考图
        img_refs = []
        for k, r in enumerate(refs):
            nid = str(20 + k)
            wf[nid] = {"class_type": "LoadImage",
                       "inputs": {"image": r, "upload": "image"}}
            img_refs.append([nid, 0])

        base_w = float(getattr(config, "SDXL_IPADAPTER_WEIGHT", 0.75))

        if len(img_refs) == 1:
            # 单人：常规 IPAdapterAdvanced
            wf["13"] = {"class_type": "IPAdapterAdvanced",
                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "combine_embeds": "concat",
                                   "start_at": 0.0, "end_at": 1.0,
                                   "embeds_scaling": "V only",
                                   "model": ["4", 0],
                                   "ipadapter": ["10", 0],
                                   "image": img_refs[0],
                                   "clip_vision": ["11", 0]}}
            model_ref = ["13", 0]
        else:
            # 双人：ImageBatch 合并两张参考图，再用 IPAdapterBatch
            wf["30"] = {"class_type": "ImageBatch",
                        "inputs": {"image1": img_refs[0],
                                   "image2": img_refs[1]}}
            wf["13"] = {"class_type": "IPAdapterBatch",
                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "start_at": 0.0, "end_at": 1.0,
                                   "embeds_scaling": "V only",
                                   "encode_batch_size": 2,
                                   "model": ["4", 0],
                                   "ipadapter": ["10", 0],
                                   "image": ["30", 0],
                                   "clip_vision": ["11", 0]}}
            model_ref = ["13", 0]'''

if old_block in t:
    t = t.replace(old_block, new_block, 1)
    log.append('OK   IP-Adapter 支持 1~2 张参考图')
else:
    log.append('SKIP 构造段锚点未命中')

# 3) 文档串
t = t.replace(
    '    · 可选挂 IP-Adapter（SDXL 版，用于角色一致性）\n'
    '      传 ref_image 时启用，weight 见 config.SDXL_IPADAPTER_WEIGHT',
    '    · 可选挂 IP-Adapter（SDXL 版，用于角色一致性）\n'
    '      · ref_image 为 str：单人镜，用 IPAdapterAdvanced\n'
    '      · ref_image 为 list（2 张）：双人镜，用 ImageBatch + IPAdapterBatch\n'
    '      · weight 见 config.SDXL_IPADAPTER_WEIGHT')

if t != o:
    io.open(IMG, 'w', encoding='utf-8').write(t)
    print('已写入 %d -> %d' % (len(o), len(t)))
print()
for l in log:
    print(' ', l)

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import manju.image_gen as ig

print()
wf1 = ig.build_sdxl_workflow(ref_image='ref_yb.png')
print('单人镜节点:', sorted(wf1.keys(), key=lambda x: int(x)))
print('  IPAdapter 类型:', wf1['13']['class_type'], ' model接:', wf1['3']['inputs']['model'])
wf2 = ig.build_sdxl_workflow(ref_image=['ref_yb.png', 'ref_ly.png'])
print('双人镜节点:', sorted(wf2.keys(), key=lambda x: int(x)))
print('  IPAdapter 类型:', wf2['13']['class_type'], ' model接:', wf2['3']['inputs']['model'])
print('  ImageBatch:', wf2['30']['inputs'])
