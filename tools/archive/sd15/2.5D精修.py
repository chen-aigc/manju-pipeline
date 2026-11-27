# -*- coding: utf-8 -*-
"""DreamShaper8 / MajicMix 精修版

修三个点：
    ① 纸灯笼（不是欧式提灯）
    ② 青绿色（偏蓝绿）
    ③ 去掉十字刺绣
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
OUT = os.path.join(HERE, '_2.5D精修')
REF = os.path.join(HERE, '_风格参考', '豆包_林越雪夜.jpg')
os.makedirs(OUT, exist_ok=True)

W, H = 640, 960

MODELS = [
    ("DS8", "DreamShaper_8.safetensors"),
    ("Majic", "majicmixRealistic_v7.safetensors"),
]

# 修正版提示词
POS = ("1boy, young chinese general, black hair tied up, "
       "(jade green:1.3), (teal green cross-collar robe:1.4), white inner collar, dark belt, "
       "white cloak over shoulders, "
       "(holding a round paper lantern:1.4), warm yellow glow, "
       "standing in front of a wooden house at snowy night, "
       "melancholy expression")

# 负面：加纸灯笼/去十字
NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "(cross:1.6), (crucifix:1.6), (cross embroidery:1.6), (symbol:1.5), "
       "(western lantern:1.4), (oil lantern:1.3), (metal lantern:1.3), "
       "japanese, anime, kimono, cel shading, flat colors, "
       "3d, photo, modern clothes, pants, sneakers, dark green, "
       "multiple people, crowd")


def build(ckpt, pos, neg, seed, ref_name, cfg=7.0,
          ipa_w=0.75, ipa_end=0.85):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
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
              "inputs": {"filename_prefix": "fine", "images": ["8", 0]}},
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
    print('2.5D 精修（纸灯笼 / 青绿 / 去十字）')
    print('=' * 76)

    ref_up = upload_file(REF, 'doubao.jpg')['name']

    for name, ckpt in MODELS:
        for k, (tag, iw) in enumerate([('a', 0.72), ('b', 0.85)]):
            wf = build(ckpt, POS, NEG, 20264201, ref_up, ipa_w=iw)
            p, info = run2('%s_%s' % (name, tag), wf)
            print('  %-10s ipa=%.2f  %s' % (name, iw, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    # 拼图
    from PIL import Image, ImageDraw, ImageFont
    items = [('豆包参考', REF),
             ('DS8_ipa72', os.path.join(OUT, 'DS8_a.png')),
             ('DS8_ipa85', os.path.join(OUT, 'DS8_b.png')),
             ('Majic_ipa72', os.path.join(OUT, 'Majic_a.png')),
             ('Majic_ipa85', os.path.join(OUT, 'Majic_b.png'))]
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 16)
    CW, CH, PAD, HEAD = 310, 465, 6, 24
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
