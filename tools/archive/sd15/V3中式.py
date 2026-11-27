# -*- coding: utf-8 -*-
"""V3.0 + 中式压制：保留动画截图感，去掉日系味"""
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
from V3对比 import (post, get, upload_file, build, run, W, H)

HOST = P.HOST
OUT = os.path.join(HERE, '_V3中式')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# 强负面：去日系 + 去暗黑
NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, (3d:1.3), (photo:1.3), "
       # 日系元素
       "(torii:1.6), (japanese shrine:1.5), (shrine gate:1.5), "
       "(japanese architecture:1.5), (kimono:1.4), (japanese garden:1.4), "
       "tatami, shoji, paper sliding door, "
       # 角色问题
       "(green hair:1.5), (feminine:1.4), (girl:1.3), "
       # 现代
       "(pants:1.4), (jeans:1.4), (sneakers:1.5), (modern clothes:1.4), "
       # 道具
       "(holding object:1.4), (staff:1.4), (broom:1.4), (pole:1.3), (sword:1.2), "
       # 其他
       "(2people:1.5), (sitting:1.3), (seated:1.3), "
       "(overly dark:1.2), (horror:1.2), (creepy:1.2)")

# 正向：中式元素强化
CHINESE = ("(chinese architecture:1.4), (ancient chinese courtyard:1.3), "
           "stone gate, mud brick wall, gray tiled roof, wooden lattice window, "
           "(chinese hanfu:1.35), cross-collar robe")

LY = ("(1boy:1.3), (male:1.3), solo, young man, "
      "(black hair:1.5), short spiky black hair, sharp eyes, masculine jawline, "
      "white inner collar, cloth sash, long sleeves")

SCREENCAP = "masterpiece, best quality, anime screencap, 2d animation frame, cinematic still, detailed background"


def build_chinese(pos, neg, seed, pose_name=None, ref_name=None, lora_w=0.35):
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
                    "inputs": {"weight": 0.55, "weight_type": "linear",
                               "combine_embeds": "concat",
                               "start_at": 0.0, "end_at": 0.65,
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
                    "inputs": {"strength": 1.0, "start_percent": 0.0, "end_percent": 0.85,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 30, "cfg": 7.0,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "cn", "images": ["8", 0]}}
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
    print('V3.0 + 中式压制')
    print('=' * 74)

    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    med_up = upload_file(os.path.join(WORK, 'medium.png'), 'm.png')['name']
    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']
    print('已上传骨架 + 参考图\n')

    SCENES = [
        ("Z1_雪夜院门", wide_up,
         "%s, %s, %s, standing outside an ancient chinese courtyard gate at night, "
         "heavy snow falling, stone steps, mud wall with gray tiled roof, "
         "one oil lantern above the gate, cold blue moonlight, warm lantern glow, "
         "full body, wide shot, 24mm lens"
         % (SCREENCAP, CHINESE, LY)),

        ("Z2_灯下室内", med_up,
         "%s, %s, %s, standing inside a dim ancient chinese house, "
         "wooden beams, paper lattice window, one oil lamp on a wooden table, "
         "warm orange light on his face, medium shot, 50mm lens"
         % (SCREENCAP, CHINESE, LY)),

        ("Z3_雪地远望", wide_up,
         "%s, %s, %s, standing on a snow covered path, "
         "looking away, distant mountain silhouette, "
         "cold pale moonlight, falling snow, quiet atmosphere, "
         "full body, wide shot, 35mm lens"
         % (SCREENCAP, CHINESE, LY)),

        ("Z4_窗前背影", med_up,
         "%s, %s, %s, standing in front of a wooden lattice window, "
         "backlit, moonlight streaming through the paper window, "
         "rim light on hair and shoulders, dark interior, "
         "medium shot, 60mm lens"
         % (SCREENCAP, CHINESE, LY)),
    ]

    for k, (name, pose, pos) in enumerate(SCENES):
        wf = build_chinese(pos, NEG, 20262801 + k, pose_name=pose, ref_name=ref)
        p, info = run2(name, wf)
        print('  %-14s %s' % (name, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:70]))

    print()
    print('输出:', OUT)
