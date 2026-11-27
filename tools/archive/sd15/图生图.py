# -*- coding: utf-8 -*-
"""图生图 + ControlNet：背景由底图决定，人物由提示词决定

关键：
    底图 = 已经生成的"雪夜院门"（有场景、有光影）
    denoise 0.5~0.6 → 保留背景，只把人物画进去
    提示词 = 极简（只管人物）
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
OUT = os.path.join(HERE, '_图生图')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# 底图候选
BASE_IMGS = [
    ("S02_雪夜院门_近", os.path.join(HERE, '_雪夜入门_素材', 'S02_雪夜院门_近.png')),
    ("R2_灯笼特写", os.path.join(HERE, '_重生成素材', 'R2_灯笼特写.png')),
    ("R4_屋内一角", os.path.join(HERE, '_重生成素材', 'R4_屋内一角.png')),
]

# 极简提示词：只写人物
POS_PERSON = ("masterpiece, best quality, anime style, "
              "1boy, black spiky hair, jade green hanfu, white inner collar, "
              "standing, looking at viewer")

NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "green hair, feminine, girl, kimono, "
       "weapon, sword, staff, holding object, "
       "pants, sneakers, modern clothes")


def build_img2img(base_name, pos, neg, seed, denoise=0.55,
                  pose_name=None, ref_name=None, lora_w=0.35):
    """图生图 + 可选 ControlNet + 可选 IP-Adapter"""
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "50": {"class_type": "LoadImage",
               "inputs": {"image": base_name, "upload": "image"}},
        "51": {"class_type": "VAEEncode",
               "inputs": {"pixels": ["50", 0], "vae": ["4", 2]}},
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
                               "start_at": 0.0, "end_at": 0.55,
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
                    "inputs": {"strength": 0.85, "start_percent": 0.0, "end_percent": 0.70,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 30, "cfg": 7.0,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": denoise, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["51", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "i2i", "images": ["8", 0]}}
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
    print('图生图：背景由底图决定')
    print('=' * 74)

    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']

    # 上传底图
    base_ups = {}
    for tag, p in BASE_IMGS:
        if os.path.exists(p):
            base_ups[tag] = upload_file(p, 'b_%s.png' % tag)['name']
            print('底图:', tag)
    print()

    # 测试组合
    tests = [
        ("I1_院门_d55", base_ups.get('S02_雪夜院门_近'), 0.55),
        ("I2_院门_d65", base_ups.get('S02_雪夜院门_近'), 0.65),
        ("I3_灯笼_d55", base_ups.get('R2_灯笼特写'), 0.55),
        ("I4_屋内_d60", base_ups.get('R4_屋内一角'), 0.60),
    ]

    for name, base, dn in tests:
        if not base:
            print('  %-14s 跳过（缺底图）' % name)
            continue
        wf = build_img2img(base, POS_PERSON, NEG, 20263201, denoise=dn,
                           pose_name=wide_up, ref_name=ref)
        p, info = run2(name, wf)
        print('  %-14s d=%.2f  %s' % (name, dn, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    # 拼图
    from PIL import Image, ImageDraw, ImageFont
    items = [(t.replace('.png',''), p) for t, p in BASE_IMGS if os.path.exists(p)]
    items += [(n, os.path.join(OUT, n+'.png')) for n in ['I1_院门_d55','I2_院门_d65','I3_灯笼_d55','I4_屋内_d60']]
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 15)
    CW, CH, PAD, HEAD = 260, 390, 6, 22
    cols = 4
    rows = (len(items)+cols-1)//cols
    sh = Image.new('RGB', (cols*(CW+PAD)+PAD, rows*(CH+HEAD+PAD)+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k, (lab, p) in enumerate(items):
        r, c = divmod(k, cols)
        x = PAD + c*(CW+PAD); y = PAD + r*(CH+HEAD+PAD)
        col = (255,210,90) if k < len(BASE_IMGS) else (140,220,140)
        d.text((x+3, y+2), lab, fill=col, font=font)
        if os.path.exists(p):
            im = Image.open(p).convert('RGB')
            rat = max(CW/im.width, CH/im.height)
            im = im.resize((int(im.width*rat), int(im.height*rat)), Image.LANCZOS)
            l = (im.width-CW)//2; t = (im.height-CH)//2
            sh.paste(im.crop((l,t,l+CW,t+CH)), (x, y+HEAD))
    out = os.path.join(OUT, '_对比.png')
    sh.save(out, quality=95)
    print()
    print('对比:', out)
