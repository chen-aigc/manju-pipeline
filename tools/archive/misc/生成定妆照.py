# -*- coding: utf-8 -*-
"""生成角色定妆照（SDXL，无 IP-Adapter），作为后续一致性锚点

要求：
  · 正面、半身、背景干净
  · 发型/服饰/发色清晰
  · 中性表情（避免情绪化表情带进所有镜头）
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
OUT = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
os.makedirs(OUT, exist_ok=True)

W, H, STEPS, CFG = 832, 1216, 28, 6.0

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, "
       "extra person, three people, crowd, multiple views, crying, angry, "
       "extreme expression, dramatic lighting")

CHARS = [
    ('月白',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "1girl, solo, standing still, facing viewer, neutral calm expression, "
     "brown hair, low ponytail, cloth string hair tie, gentle brown eyes, soft round face, "
     "beige hanfu, cross-collar robe, linen texture, pale cream skirt, cloth sash, "
     "medium shot, upper body, front view, clearly visible face, "
     "plain light background, soft even lighting, full head in frame"),
    ('林越',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "1boy, solo, standing still, facing viewer, neutral calm expression, "
     "black hair, spiky hair, sharp eyes, masculine face, handsome, "
     "jade green chinese hanfu, white inner collar, cloth sash, "
     "medium shot, upper body, front view, clearly visible face, "
     "plain light background, soft even lighting, full head in frame"),
]


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def build(pos, seed):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0,
                         "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "char", "images": ["8", 0]}},
    }


def run(name, wf):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败', str(r)[:200])
        return None
    for _ in range(900):
        time.sleep(2)
        try:
            hh = get('/history/%s' % pid)
        except Exception:
            continue
        if pid in hh:
            st = hh[pid].get('status', {})
            if st.get('status_str') == 'error':
                print('  出错:', str(st.get('messages'))[:300])
                return None
            imgs = hh[pid].get('outputs', {}).get('9', {}).get('images', [])
            if not imgs:
                return None
            i = imgs[0]
            q = urllib.parse.urlencode({'filename': i['filename'],
                                        'subfolder': i.get('subfolder', ''),
                                        'type': i.get('type', 'output')})
            dst = os.path.join(OUT, name + '.png')
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            print('  %-10s %.0f 秒 -> %s' % (name, time.time() - t0, os.path.basename(dst)))
            return dst
    return None


if __name__ == '__main__':
    print('=' * 70)
    print('生成角色定妆照（每个角色 2 个 seed 供挑选）')
    print('=' * 70)
    for cname, pos in CHARS:
        for k, seed in enumerate([551001, 551002], 1):
            run('%s_%d' % (cname, k), build(pos, seed))
    print()
    print('输出:', OUT)
