# -*- coding: utf-8 -*-
"""林越参考图 v2：去掉 cross 词 + 加宗教负面词

关键修正：
    ① 正面不用 cross-collar（会被理解成十字架）
    ② 用 wrap-front robe / overlapping front
    ③ 负面压制所有宗教符号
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
from V3对比 import post, get, upload_file

HOST = P.HOST
OUT = os.path.join(HERE, '_林越v2')
os.makedirs(OUT, exist_ok=True)

W, H = 640, 960
CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# 正向：完全避开 cross 这个词
POS = ("1boy, solo, young man, black spiky hair, sharp eyes, "
       "(jade green wrap-front robe:1.5), (overlapping front:1.35), "
       "(white inner shirt:1.35), (black cloth belt:1.35), "
       "(long sleeves:1.3), (ankle length robe:1.2), "
       "standing, medium shot, facing viewer, "
       "plain warm beige wall, soft light")

# 负面：宗教 + 错误服装
NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       # 宗教符号（新加）
       "(cross:1.7), (crucifix:1.7), (cross necklace:1.6), "
       "(cross symbol:1.7), (holy symbol:1.6), (religious:1.6), "
       "(nun:1.6), (priest:1.6), (clerical robe:1.7), (cassock:1.6), "
       "(ceremonial gown:1.5), (altar boy:1.5), "
       # 错误服装
       "(black robe:1.5), (black coat:1.5), (kimono:1.5), "
       "(white robe:1.4), (bathrobe:1.5), (yukata:1.5), "
       "(flowing ribbon:1.5), (trailing cloth:1.5), "
       # 角色
       "(green hair:1.5), (feminine:1.4), (girl:1.3), "
       # 道具
       "(holding:1.5), (weapon:1.5), (sword:1.5), (staff:1.5), "
       # 其他
       "(2people:1.5), (japanese:1.4), (modern clothes:1.4), "
       "(symbol:1.4), (emblem:1.4)")


def build(pos, neg, seed, lora_w=0.28, cfg=7.0):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
    }
    clip_ref = ["4", 1]
    model_ref = ["4", 0]
    if lora_w > 0:
        wf["20"] = {"class_type": "LoraLoader",
                    "inputs": {"lora_name": P.LORA, "strength_model": lora_w,
                               "strength_clip": lora_w,
                               "model": ["4", 0], "clip": ["4", 1]}}
        clip_ref = ["20", 1]
        model_ref = ["20", 0]
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": clip_ref}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": clip_ref}}
    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 32, "cfg": cfg,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "lyv2", "images": ["8", 0]}}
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
    print('林越 v2：去 cross 词 + 宗教负面')
    print('=' * 74)
    print('正向:', POS[:110], '...')
    print()

    for k, seed in enumerate([772001, 772002, 772003, 772004]):
        wf = build(POS, NEG, seed)
        p, info = run2('V2_%d' % (k + 1), wf)
        print('  V2_%d  %s' % (k + 1, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 16)
    CW, CH, PAD, HEAD = 340, 510, 6, 24
    sh = Image.new('RGB', (4*(CW+PAD)+PAD, CH+HEAD+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k in range(4):
        x = PAD + k*(CW+PAD)
        d.text((x+3, 2), 'V2_%d' % (k + 1), fill=(140,220,140), font=font)
        p = os.path.join(OUT, 'V2_%d.png' % (k + 1))
        if os.path.exists(p):
            im = Image.open(p).convert('RGB')
            rat = max(CW/im.width, CH/im.height)
            im = im.resize((int(im.width*rat), int(im.height*rat)), Image.LANCZOS)
            l = (im.width-CW)//2; t = (im.height-CH)//2
            sh.paste(im.crop((l,t,l+CW,t+CH)), (x, HEAD))
    out = os.path.join(OUT, '_候选.png')
    sh.save(out, quality=96)
    print()
    print('候选:', out)
