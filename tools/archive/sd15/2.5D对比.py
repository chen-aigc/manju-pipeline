# -*- coding: utf-8 -*-
"""2.5D 底模对比：4 个底模 × 豆包参考图

目标：找出最接近豆包那张"国风 2.5D 厚涂"效果的 SD1.5 底模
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
OUT = os.path.join(HERE, '_2.5D对比')
REF = os.path.join(HERE, '_风格参考', '豆包_林越雪夜.jpg')
os.makedirs(OUT, exist_ok=True)

W, H = 640, 960

MODELS = [
    ("CounterfeitV30", "Counterfeit-V3.0_fix_fp16.safetensors", 6.5),
    ("DreamShaper8",   "DreamShaper_8.safetensors", 7.0),
    ("MajicMix",       "majicmixRealistic_v7.safetensors", 7.0),
    ("CounterfeitV25", "Counterfeit-V2.5_fp16.safetensors", 7.0),
]

POS = ("1boy, young chinese general, black hair tied up, "
       "jade green cross-collar robe, white inner collar, dark belt, "
       "holding a paper lantern, "
       "standing in front of a wooden house at snowy night, "
       "melancholy expression")

NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "japanese, anime, kimono, cel shading, flat colors, "
       "3d, photo, modern clothes, pants, sneakers, "
       "multiple people, crowd")


def build(ckpt, pos, neg, seed, ref_name, cfg=7.0,
          ipa_w=0.75, ipa_end=0.85, lora_w=0.0):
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
                "inputs": {"weight": ipa_w, "weight_type": "linear",
                           "combine_embeds": "concat",
                           "start_at": 0.0, "end_at": ipa_end,
                           "embeds_scaling": "V only",
                           "model": model_ref, "ipadapter": ["10", 0],
                           "image": ["12", 0], "clip_vision": ["11", 0]}}
    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 30, "cfg": cfg,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": ["13", 0],
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "m25", "images": ["8", 0]}}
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
    print('=' * 76)
    print('2.5D 底模对比（同一参考图 + 同一提示词 + 同 seed）')
    print('=' * 76)

    ref_up = upload_file(REF, 'doubao.jpg')['name']
    print('参考图:', ref_up)
    print()

    for name, ckpt, cfg in MODELS:
        wf = build(ckpt, POS, NEG, 20264101, ref_up, cfg=cfg)
        p, info = run2(name, wf)
        print('  %-16s cfg=%.1f  %s' % (name, cfg, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    # 拼图
    from PIL import Image, ImageDraw, ImageFont
    items = [('豆包参考', REF)] + [(n, os.path.join(OUT, n+'.png')) for n, _, _ in MODELS]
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
