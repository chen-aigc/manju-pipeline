# -*- coding: utf-8 -*-
"""提示词压缩对比：长版 vs 中版 vs 短版

同一个场景（林越站在雪夜院门前），同一骨架，同一参考图，
唯一变量：提示词长度。

验证假设：减到 20 词以内，场景不再是"圆形背景"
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
OUT = os.path.join(HERE, '_提示词压缩')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
FACE_DIR = os.path.join(HERE, '_脸部参考')
os.makedirs(OUT, exist_ok=True)

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# ===== 三个长度的提示词 =====
PROMPTS = {
    # 长版（51 词）：现在的完整配置
    "长版51词": (
        "masterpiece, best quality, anime style, "
        "(1boy:1.3), (male:1.3), solo, young man, "
        "(black hair:1.5), short spiky black hair, sharp eyes, masculine jawline, "
        "(jade green hanfu:1.35), cross-collar robe, white inner collar, "
        "(empty hands:1.4), long sleeves, "
        "standing outside an ancient chinese courtyard gate at night, "
        "snow falling, stone steps, mud brick wall, gray tiled roof, "
        "one oil lantern above the gate, cold moonlight, warm lantern glow, "
        "full body, wide shot, detailed background"
    ),

    # 中版（28 词）：去掉质量词、光影、大部分形容词
    "中版28词": (
        "1boy, black spiky hair, jade green hanfu, white inner collar, "
        "empty hands, "
        "standing outside chinese courtyard gate, snow, "
        "stone steps, gray tiled roof, lantern, "
        "full body, night"
    ),

    # 短版（14 词）：只留核心
    "短版14词": (
        "1boy, black spiky hair, jade green hanfu, "
        "snowy courtyard, wooden gate, "
        "full body, night"
    ),

    # 极短（8 词）：测试极限
    "极短8词": (
        "1boy, black hair, jade green hanfu, snowy courtyard, full body"
    ),
}

NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "green hair, feminine, girl, kimono, "
       "(weapon:1.6), (sword:1.6), (staff:1.6), (umbrella:1.6), "
       "(holding:1.5), pants, sneakers, modern clothes")


def build(pos, neg, seed, pose_name, ref_name, denoise=None, base_name=None,
          lora_w=0.35, ipa_w=0.70, ipa_end=0.55):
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
                    "inputs": {"weight": ipa_w, "weight_type": "linear",
                               "combine_embeds": "concat",
                               "start_at": 0.0, "end_at": ipa_end,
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
                    "inputs": {"strength": 0.90, "start_percent": 0.0, "end_percent": 0.75,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    latent = ["5", 0]
    if base_name and denoise is not None:
        wf["50"] = {"class_type": "LoadImage",
                    "inputs": {"image": base_name, "upload": "image"}}
        wf["51"] = {"class_type": "VAEEncode",
                    "inputs": {"pixels": ["50", 0], "vae": ["4", 2]}}
        latent = ["51", 0]
    else:
        denoise = 1.0

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 30, "cfg": 7.0,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": denoise, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": latent}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "cmp", "images": ["8", 0]}}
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
    print('提示词长度对比（同一骨架/参考图/seed）')
    print('=' * 74)

    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']

    for k, (tag, pos) in enumerate(PROMPTS.items()):
        n = len(pos.replace(',', ' ').split())
        wf = build(pos, NEG, 20263401, wide_up, ref)
        p, info = run2(tag, wf)
        print('  %-10s %2d 词  %s' % (tag, n, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    # 拼图
    from PIL import Image, ImageDraw, ImageFont
    items = [(t, os.path.join(OUT, t+'.png')) for t in PROMPTS.keys()]
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 16)
    CW, CH, PAD, HEAD = 320, 480, 6, 24
    sh = Image.new('RGB', (4*(CW+PAD)+PAD, CH+HEAD+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k, (lab, p) in enumerate(items):
        x = PAD + k*(CW+PAD)
        d.text((x+3, 2), lab, fill=(140,220,140), font=font)
        if os.path.exists(p):
            im = Image.open(p).convert('RGB')
            rat = max(CW/im.width, CH/im.height)
            im = im.resize((int(im.width*rat), int(im.height*rat)), Image.LANCZOS)
            l = (im.width-CW)//2; t = (im.height-CH)//2
            sh.paste(im.crop((l,t,l+CW,t+CH)), (x, HEAD))
    out = os.path.join(OUT, '_对比.png')
    sh.save(out, quality=96)
    print()
    print('对比:', out)
