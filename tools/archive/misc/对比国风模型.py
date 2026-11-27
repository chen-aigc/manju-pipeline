# -*- coding: utf-8 -*-
"""GuoFeng4.2XL vs Animagine：同一提示词直接对比"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

HOST = 'http://127.0.0.1:8188'
OUT = r'D:\deepseek文件区\manju\_国风模型对比'
os.makedirs(OUT, exist_ok=True)

CKPTS = [
    ('guofeng', 'Guofeng4.2XL.safetensors'),
    ('animagine', 'animagine-xl-4.0.safetensors'),
]

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, bed, sofa, "
       "extra person, three people, crowd")


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def build(ckpt, pos, seed, w=832, h=1216):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": 26, "cfg": 6.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0,
                         "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "cmp", "images": ["8", 0]}},
    }


def run(name, wf):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败', r)
        return None
    for _ in range(600):
        time.sleep(2)
        try:
            hh = get('/history/%s' % pid)
        except Exception:
            continue
        if pid in hh:
            imgs = hh[pid].get('outputs', {}).get('9', {}).get('images', [])
            if not imgs:
                return None
            i = imgs[0]
            q = urllib.parse.urlencode({'filename': i['filename'],
                                        'subfolder': i.get('subfolder', ''),
                                        'type': i.get('type', 'output')})
            dst = os.path.join(OUT, name + '.png')
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            print('  %-28s %.0f 秒' % (name, time.time() - t0))
            return dst
    return None


TESTS = [
    ('01_two_people',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "inside an old chinese room, mud walls, wooden beams, paper window, low wooden table, "
     "a young woman with brown ponytail in beige hanfu on the left, "
     "a young man with black spiky hair in jade green hanfu on the right, "
     "both adults, same height, two people, medium shot, waist up, oil lamp, warm lamplight"),
    ('02_empty_snow',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "outside a chinese courtyard gate at night, wooden gate, stone steps, snow covered ground, "
     "empty scene, no people, falling snow, cold blue night air, wide shot"),
    ('03_closeup_man',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "close-up portrait of a young man with black spiky hair, sharp eyes, handsome masculine face, "
     "dried blood on cheek, warm candlelight from the side, ancient chinese room background"),
]

if __name__ == '__main__':
    print('=' * 70)
    print('GuoFeng4.2XL vs Animagine XL 4.0  同 prompt / 同 seed')
    print('=' * 70)
    for tname, tpos in TESTS:
        print()
        print(tname)
        for tag, ckpt in CKPTS:
            run('%s_%s' % (tname, tag), build(ckpt, tpos, seed=77001))
    print()
    print('输出:', OUT)
