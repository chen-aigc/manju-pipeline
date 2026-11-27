# -*- coding: utf-8 -*-
"""A 路线：长安三万里式水墨国风（纯提示词逼近）

视觉目标：
    · 水墨晕染的插画感
    · 中国传统色（黛青、赭石、朱砂）
    · 干净线稿 + 淡彩
    · 柔和的灯笼光、天光
    · 电影级构图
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

import SD15完整管线 as P
from V3对比 import post, get, upload_file, W, H

HOST = P.HOST
OUT = os.path.join(HERE, '_水墨国风')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# ===== 水墨国风正向词 =====
INK = ("(chinese ink wash painting:1.3), traditional chinese painting style, "
       "watercolor wash, ink bleed, (muted colors:1.2), "
       "indigo and cinnabar palette, soft gradient, "
       "clean ink lineart, (2d animated film:1.2), cinematic composition, "
       "atmospheric perspective, misty background")

# 中式场景
CHINESE_SCENE = ("ancient chinese courtyard, gray tiled roof, mud brick wall, "
                 "wooden lattice window, stone steps, hanfu era")

LY = ("(1boy:1.3), (male:1.3), solo, young man, "
      "(black hair:1.4), short spiky black hair, sharp eyes, masculine jawline, "
      "(jade green hanfu:1.3), cross-collar robe, white inner collar, "
      "(empty hands:1.3), long sleeves")

# 负面：压制动画色、高饱和、日系、道具
NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "(3d:1.4), (photo:1.4), "
       # 压制"动画感"
       "(cel shading:1.3), (high saturation:1.3), (vivid colors:1.2), "
       "(plastic:1.2), (glossy:1.2), "
       # 日系
       "(torii:1.6), (japanese shrine:1.5), (japanese architecture:1.5), "
       "(kimono:1.4), tatami, shoji, "
       # 角色
       "(green hair:1.5), (feminine:1.4), (girl:1.3), "
       # 道具
       "(weapon:1.5), (sword:1.5), (staff:1.5), (broom:1.4), (pole:1.4), "
       "(holding object:1.4), "
       # 现代
       "(pants:1.4), (sneakers:1.5), (modern clothes:1.4), "
       # 其他
       "(2people:1.5), (overly dark:1.3), (underexposed:1.3), (horror:1.2)")


def build(pos, neg, seed, pose_name=None, ref_name=None, lora_w=0.30):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
    }
    clip_ref, model_ref = ["4", 1], ["4", 0]
    if lora_w > 0:
        wf["20"] = {"class_type": "LoraLoader",
                    "inputs": {"lora_name": P.LORA, "strength_model": lora_w,
                               "strength_clip": lora_w,
                               "model": ["4", 0], "clip": ["4", 1]}}
        clip_ref, model_ref = ["20", 1], ["20", 0]
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": clip_ref}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": clip_ref}}

    if ref_name:
        wf["10"] = {"class_type": "IPAdapterModelLoader",
                    "inputs": {"ipadapter_file": P.IPADAPTER}}
        wf["11"] = {"class_type": "CLIPVisionLoader",
                    "inputs": {"clip_name": P.CLIP_VISION}}
        wf["12"] = {"class_type": "LoadImage",
                    "inputs": {"image": ref_name, "upload": "image"}}
        wf["13"] = {"class_type": "IPAdapterAdvanced",
                    "inputs": {"weight": 0.50, "weight_type": "linear",
                               "combine_embeds": "concat",
                               "start_at": 0.0, "end_at": 0.60,
                               "embeds_scaling": "V only",
                               "model": model_ref, "ipadapter": ["10", 0],
                               "image": ["12", 0], "clip_vision": ["11", 0]}}
        model_ref = ["13", 0]

    pos_ref, neg_ref = ["6", 0], ["7", 0]
    if pose_name:
        wf["30"] = {"class_type": "LoadImage",
                    "inputs": {"image": pose_name, "upload": "image"}}
        wf["31"] = {"class_type": "ControlNetLoader",
                    "inputs": {"control_net_name": P.CN_MODEL}}
        wf["32"] = {"class_type": "ControlNetApplyAdvanced",
                    "inputs": {"strength": 0.95, "start_percent": 0.0, "end_percent": 0.80,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 32, "cfg": 7.0,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "ink", "images": ["8", 0]}}
    return wf


def run2(name, wf):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败: ' + str(r)[:160]
    for _ in range(900):
        time.sleep(2)
        try:
            hh = get('/history/%s' % pid)
        except Exception:
            continue
        if pid in hh:
            st = hh[pid].get('status', {})
            if st.get('status_str') == 'error':
                msg = ''
                for m in st.get('messages', []):
                    if m[0] == 'execution_error':
                        msg = '%s: %s' % (m[1].get('node_type'),
                                          str(m[1].get('exception_message'))[:130])
                return None, msg
            imgs = hh[pid].get('outputs', {}).get('9', {}).get('images', [])
            if not imgs:
                return None, '无输出'
            i = imgs[0]
            q = urllib.parse.urlencode({'filename': i['filename'],
                                        'subfolder': i.get('subfolder', ''),
                                        'type': i.get('type', 'output')})
            dst = os.path.join(OUT, name + '.png')
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            return dst, round(time.time() - t0, 1)
    return None, '超时'


if __name__ == '__main__':
    print('=' * 74)
    print('水墨国风（长安三万里式）')
    print('=' * 74)

    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    med_up = upload_file(os.path.join(WORK, 'medium.png'), 'm.png')['name']
    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']
    print('素材已上传\n')

    SCENES = [
        ("K1_雪夜院门",
         "%s, %s, %s, %s, standing outside an ancient chinese courtyard at night, "
         "heavy snow falling, stone steps, gray tiled roof, one dim lantern, "
         "cold moonlight through mist, full body, wide shot"
         % (INK, CHINESE_SCENE, LY, "muted indigo palette")),

        ("K2_灯下",
         "%s, %s, %s, standing inside a dim ancient chinese room, "
         "wooden beams, paper lattice window, one oil lamp, "
         "warm amber light, soft shadow, medium shot"
         % (INK, CHINESE_SCENE, LY)),

        ("K3_雪原",
         "%s, %s, standing alone on a vast snow field, "
         "distant mountain silhouette in mist, falling snow, "
         "ink wash landscape, minimal composition, quiet"
         % (INK, LY)),

        ("K4_窗前",
         "%s, %s, %s, standing beside a wooden lattice window, "
         "moonlight streaming through paper, backlit silhouette, "
         "rim light, dust motes, medium shot"
         % (INK, CHINESE_SCENE, LY)),
    ]

    for k, (name, pos) in enumerate(SCENES):
        pose = wide_up if k in (0, 2) else med_up
        refn = ref if k != 2 else None
        wf = build(pos, NEG, 20262901 + k, pose_name=pose, ref_name=refn)
        p, info = run2(name, wf)
        print('  %-14s %s' % (name, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:70]))

    print()
    print('输出:', OUT)
