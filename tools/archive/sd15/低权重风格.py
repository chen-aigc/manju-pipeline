# -*- coding: utf-8 -*-
"""低权重 IPA + 正向风格词

组合策略：
    IPA 0.3~0.4  → 只传递质感/色调，不抢人物
    正向风格词    → 补画风
    角色描述      → 保证人物对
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
OUT = os.path.join(HERE, '_低权重风格')
REF = os.path.join(HERE, '_风格参考', '豆包_林越雪夜.jpg')
os.makedirs(OUT, exist_ok=True)

W, H = 640, 960

# 正向风格词（从豆包参考图提取的特征）
STYLE_WORDS = ("(painterly:1.3), (visible brushstrokes:1.2), "
               "(rich color depth:1.2), (chinese semi-realistic:1.3), "
               "(soft rim light:1.2), (detailed textures:1.15)")

# 人物 + 动作 + 场景
SUBJECT = ("1boy, young chinese general, black hair tied up, sharp eyes, "
           "jade green cross-collar robe, white inner collar, dark belt, "
           "white cloak over shoulders, "
           "holding a paper lantern in hand, warm yellow glow, "
           "standing in front of a wooden house at snowy night, "
           "melancholy expression")

NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "(cross:1.6), (crucifix:1.6), (cross embroidery:1.6), "
       "(camping lantern:1.4), (hurricane lantern:1.4), (electric lamp:1.3), "
       "japanese, anime, kimono, cel shading, flat colors, "
       "3d, photo, photorealistic, real person, "
       "modern clothes, pants, sneakers, multiple people, crowd")

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"


def build(pos, neg, seed, ref_name, cfg=7.0, ipa_w=0.35, ipa_end=0.70):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
        "10": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": P.IPADAPTER}},
        "11": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": P.CLIP_VISION}},
        "12": {"class_type": "LoadImage",
               "inputs": {"image": ref_name, "upload": "image"}},
        "13": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": ipa_w, "weight_type": "linear",
                          "combine_embeds": "concat",
                          "start_at": 0.0, "end_at": ipa_end,
                          "embeds_scaling": "V only",
                          "model": ["4", 0], "ipadapter": ["10", 0],
                          "image": ["12", 0], "clip_vision": ["11", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": 30, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["13", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "lw", "images": ["8", 0]}},
    }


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
    print('=' * 76)
    print('低权重 IPA + 正向风格词')
    print('=' * 76)

    ref_up = upload_file(REF, 'doubao.jpg')['name']

    tests = [
        ("W03", 0.30, 0.65, 7.0),
        ("W035", 0.35, 0.70, 7.0),
        ("W04", 0.40, 0.75, 7.0),
        ("W04_cfg6", 0.40, 0.75, 6.0),
    ]

    pos = STYLE_WORDS + ", " + SUBJECT

    for name, iw, ie, cfg in tests:
        wf = build(pos, NEG, 20264401, ref_up, cfg=cfg, ipa_w=iw, ipa_end=ie)
        p, info = run2(name, wf)
        print('  %-10s ipa=%.2f cfg=%.1f  %s' % (
            name, iw, cfg, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    from PIL import Image, ImageDraw, ImageFont
    items = [('豆包参考', REF)] + [(n, os.path.join(OUT, n+'.png')) for n, *_ in tests]
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 16)
    CW, CH, PAD, HEAD = 300, 450, 6, 24
    sh = Image.new('RGB', (5*(CW+PAD)+PAD, CH+HEAD+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k, (lab, p) in enumerate(items):
        x = PAD + k*(CW+PAD)
        d.text((x+3, 2), lab, fill=(255,210,90) if k == 0 else (140,220,140), font=font)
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
