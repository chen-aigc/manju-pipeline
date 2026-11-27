# -*- coding: utf-8 -*-
"""单独重做林越正面参考图（服装写死）

问题：chars_v3/林越/01_front.png 穿的是黑色宽袍
修法：纯提示词 + 服装结构词 + 强负面，不用任何参考图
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
OUT = os.path.join(HERE, '_林越重做')
os.makedirs(OUT, exist_ok=True)

W, H = 640, 960
CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# ===== 服装写死（结构描述，不用 hanfu 这个模糊词）=====
POS = ("1boy, solo, young man, black spiky hair, sharp eyes, "
       "(jade green cross-collar robe:1.5), (white inner collar:1.4), "
       "(black cloth sash:1.4), (long sleeves:1.3), "
       "(full length robe:1.3), (pale colored pants:1.2), "
       "standing, upper body, facing viewer, "
       "plain warm beige wall, soft light")

# 强负面：压制黑色衣服、浴衣、飘带
NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       # 压制错误服装
       "(black robe:1.6), (black coat:1.6), (black kimono:1.6), "
       "(dark clothes:1.5), (bathrobe:1.5), (yukata:1.5), "
       "(one-piece robe:1.4), (clothing on floor:1.5), "
       "(flowing ribbon:1.5), (trailing cloth:1.5), (scarf:1.4), "
       # 角色问题
       "(green hair:1.5), (feminine:1.4), (girl:1.3), "
       # 道具
       "(holding:1.5), (weapon:1.5), (sword:1.5), (staff:1.5), "
       "(prop:1.4), (object in hand:1.5), "
       # 其他
       "(2people:1.5), (circle background:1.4), (stage:1.4), "
       "(japanese kimono:1.4), (modern clothes:1.4)")


def build(pos, neg, seed, lora_w=0.30):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
    }
    clip_ref = ["4", 1]
    if lora_w > 0:
        wf["20"] = {"class_type": "LoraLoader",
                    "inputs": {"lora_name": P.LORA, "strength_model": lora_w,
                               "strength_clip": lora_w,
                               "model": ["4", 0], "clip": ["4", 1]}}
        clip_ref = ["20", 1]
        model_ref = ["20", 0]
    else:
        model_ref = ["4", 0]
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": clip_ref}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": clip_ref}}
    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 32, "cfg": 7.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "ly2", "images": ["8", 0]}}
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
    print('重做林越参考图（服装写死）')
    print('=' * 74)
    print('正向:', POS[:100], '...')
    print()

    # 4 个 seed，挑最好的
    for k, seed in enumerate([771001, 771002, 771003, 771004]):
        wf = build(POS, NEG, seed)
        p, info = run2('LY_%d' % (k + 1), wf)
        print('  LY_%d  %s' % (k + 1, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    # 拼图
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 16)
    CW, CH, PAD, HEAD = 340, 510, 6, 24
    sh = Image.new('RGB', (4*(CW+PAD)+PAD, CH+HEAD+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k in range(4):
        x = PAD + k*(CW+PAD)
        d.text((x+3, 2), 'LY_%d' % (k + 1), fill=(140,220,140), font=font)
        p = os.path.join(OUT, 'LY_%d.png' % (k + 1))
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
