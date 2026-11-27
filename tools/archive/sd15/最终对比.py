# -*- coding: utf-8 -*-
"""V2.5 vs V3.0 最终对比：用同一套"最稳配置"各生成一张

配置（今天验证出来的最优）：
    短提示词 + 中式场景 + 骨架 + 角色参考图
    V2.5：LoRA 0.45
    V3.0：LoRA 0.30 + EasyNegative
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
OUT = os.path.join(HERE, '_最终对比')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)

# 同一场景：林越站在雪夜院门前
POS = ("masterpiece, best quality, anime style, "
       "(1boy:1.3), (male:1.3), solo, young man, "
       "(black hair:1.5), short spiky black hair, sharp eyes, masculine jawline, "
       "(jade green hanfu:1.35), cross-collar robe, white inner collar, "
       "(empty hands:1.4), long sleeves, "
       "standing outside an ancient chinese courtyard gate at night, "
       "snow falling, stone steps, mud brick wall, gray tiled roof, "
       "one oil lantern above the gate, cold moonlight, warm lantern glow, "
       "full body, wide shot, detailed background")

NEG_COMMON = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
              "watermark, text, signature, "
              "(3d:1.3), (photo:1.4), "
              "(torii:1.6), (japanese architecture:1.5), (kimono:1.4), tatami, "
              "(green hair:1.5), (feminine:1.4), (girl:1.3), "
              "(weapon:1.5), (sword:1.5), (staff:1.5), (pole:1.4), "
              "(holding object:1.4), "
              "(pants:1.4), (sneakers:1.5), (modern clothes:1.4), "
              "(2people:1.5), (sitting:1.3)")


def build(ckpt, pos, neg, seed, pose_name, ref_name, lora_w):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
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
    wf["30"] = {"class_type": "LoadImage",
                "inputs": {"image": pose_name, "upload": "image"}}
    wf["31"] = {"class_type": "ControlNetLoader",
                "inputs": {"control_net_name": P.CN_MODEL}}
    wf["32"] = {"class_type": "ControlNetApplyAdvanced",
                "inputs": {"strength": 1.0, "start_percent": 0.0, "end_percent": 0.85,
                           "positive": ["6", 0], "negative": ["7", 0],
                           "control_net": ["31", 0], "image": ["30", 0]}}
    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": 20263101, "steps": 30, "cfg": 7.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": ["13", 0],
                          "positive": ["32", 0], "negative": ["32", 1],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "fin", "images": ["8", 0]}}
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
    print('V2.5 vs V3.0 最终对比（同一提示词/骨架/参考）')
    print('=' * 74)

    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']

    configs = [
        ("V25_最终", "Counterfeit-V2.5_fp16.safetensors",
         NEG_COMMON, 0.45),
        ("V30_最终", "Counterfeit-V3.0_fix_fp16.safetensors",
         "EasyNegative, " + NEG_COMMON, 0.30),
    ]

    for name, ckpt, neg, lw in configs:
        wf = build(ckpt, POS, neg, 20263101, wide_up, ref, lw)
        p, info = run2(name, wf)
        print('  %-12s LoRA %.2f  %s' % (name, lw, ('%.0fs' % info) if p else 'FAIL'))

    # 拼对比图
    from PIL import Image, ImageDraw, ImageFont
    files = [('V2.5', os.path.join(OUT, 'V25_最终.png')),
             ('V3.0', os.path.join(OUT, 'V30_最终.png'))]
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 22)
    CW, CH, PAD, HEAD = 560, 840, 10, 34
    sh = Image.new('RGB', (2*(CW+PAD)+PAD, CH+HEAD+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k, (lab, p) in enumerate(files):
        x = PAD + k*(CW+PAD)
        d.text((x+6, 4), lab, fill=(140,220,140), font=font)
        if os.path.exists(p):
            im = Image.open(p).convert('RGB')
            r = max(CW/im.width, CH/im.height)
            im = im.resize((int(im.width*r), int(im.height*r)), Image.LANCZOS)
            l=(im.width-CW)//2; t=(im.height-CH)//2
            sh.paste(im.crop((l,t,l+CW,t+CH)), (x, HEAD))
    out = os.path.join(OUT, '_最终对比.png')
    sh.save(out, quality=96)
    print()
    print('对比图:', out)
