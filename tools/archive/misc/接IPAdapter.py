# -*- coding: utf-8 -*-
"""给 build_sdxl_workflow 增加 IP-Adapter 支持（SDXL 专用）"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

CFG = r'D:\deepseek文件区\manju\src\manju\config.py'
IMG = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
log = []

# ---------- config ----------
c = io.open(CFG, encoding='utf-8').read()
c0 = c
if 'SDXL_IPADAPTER' not in c:
    anchor = 'SDXL_SHOT_TYPES = set('
    idx = c.find(anchor)
    if idx >= 0:
        block = '''# SDXL IP-Adapter（角色一致性）
# 实测 weight=0.75 时跨镜发型/服装/脸型最稳
SDXL_IPADAPTER = env("SDXL_IPADAPTER", "ip-adapter-plus_sdxl_vit-h.safetensors")
SDXL_CLIP_VISION = env("SDXL_CLIP_VISION",
                       "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors")
SDXL_IPADAPTER_WEIGHT = float(env("SDXL_IPADAPTER_WEIGHT", "0.75"))

'''
        c = c[:idx] + block + c[idx:]
        log.append('OK   config: SDXL_IPADAPTER / CLIP_VISION / WEIGHT')
    else:
        log.append('SKIP config: 锚点未命中')
else:
    log.append('SKIP config: 已存在')
if c != c0:
    io.open(CFG, 'w', encoding='utf-8').write(c)

# ---------- image_gen ----------
t = io.open(IMG, encoding='utf-8').read()
t0 = t

OLD_SIG = 'def build_sdxl_workflow(ckpt=None):'
NEW_SIG = 'def build_sdxl_workflow(ckpt=None, ref_image=None):'
if OLD_SIG in t and 'ref_image=None' not in t:
    t = t.replace(OLD_SIG, NEW_SIG, 1)
    log.append('OK   build_sdxl_workflow 增加 ref_image 参数')

# 文档串
t = t.replace(
    '    · 不挂 IP-Adapter（ip-adapter_sd15.bin 同样是 SD1.5 专用）',
    '    · 可选挂 IP-Adapter（SDXL 版，用于角色一致性）\n'
    '      传 ref_image 时启用，weight 见 config.SDXL_IPADAPTER_WEIGHT')

# 构造逻辑：有 ref_image 时插入 IP-Adapter 节点链
OLD_RET = '''    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": 123456789, "steps": steps, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "manju_xl", "images": ["8", 0]}},
    }'''

NEW_RET = '''    wf = {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "manju_xl", "images": ["8", 0]}},
    }

    model_ref = ["4", 0]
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
        model_ref = ["13", 0]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": 123456789, "steps": steps, "cfg": cfg,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"]["inputs"]["samples"] = ["3", 0]
    return wf'''

if OLD_RET in t:
    t = t.replace(OLD_RET, NEW_RET, 1)
    log.append('OK   工作流支持 IP-Adapter 节点链')
else:
    log.append('SKIP 返回结构锚点未命中')

# generate_one：SDXL 分支传参考图
OLD_PICK = '''    elif getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        # SDXL：IP-Adapter / LoRA 都是 SD1.5 专用，这里一律不走参考图
        wf = build_sdxl_workflow()'''
NEW_PICK = '''    elif getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        # SDXL：用 SDXL 版 IP-Adapter（需先上传参考图，名字由上层传入）
        wf = build_sdxl_workflow(ref_image=ref_image)'''
if OLD_PICK in t:
    t = t.replace(OLD_PICK, NEW_PICK, 1)
    log.append('OK   generate_one SDXL 分支支持 ref_image')

# generate_one 签名加 ref_image
OLD_S = '''def generate_one(image_prompt, negative_prompt=None, seed=None, size=None,
                 workflow=None, out_path=None, max_retry=None, use_ref=False,
                 require_head=True, keep_seed_on_retry=False):'''
NEW_S = '''def generate_one(image_prompt, negative_prompt=None, seed=None, size=None,
                 workflow=None, out_path=None, max_retry=None, use_ref=False,
                 require_head=True, keep_seed_on_retry=False, ref_image=None):'''
if OLD_S in t:
    t = t.replace(OLD_S, NEW_S, 1)
    log.append('OK   generate_one 签名加 ref_image')

if t != t0:
    io.open(IMG, 'w', encoding='utf-8').write(t)
    print('image_gen 已写入 %d -> %d' % (len(t0), len(t)))
print()
for l in log:
    print(' ', l)

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import manju.config as cc
import manju.image_gen as ig

print()
print('验证：')
wf0 = ig.build_sdxl_workflow()
print('  无参考图节点:', sorted(wf0.keys()))
wf1 = ig.build_sdxl_workflow(ref_image='ref_yuebai.png')
print('  有参考图节点:', sorted(wf1.keys()))
print('  KSampler model 接:', wf1['3']['inputs']['model'])
print('  weight:', wf1['13']['inputs']['weight'])
