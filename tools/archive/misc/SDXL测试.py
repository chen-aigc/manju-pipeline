# -*- coding: utf-8 -*-
"""
SDXL 测试：用独立工作流（不依赖 manju 的 SD1.5 workflow）
    CheckpointLoaderSimple → CLIPTextEncode×2 → EmptyLatentImage(1024) → KSampler → VAEDecode → SaveImage

不加载 hanfuSong LoRA（那是 SD1.5 的，SDXL 用不了）。
"""
import sys
import json
import time
import os
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
OUT = r'D:\deepseek文件区\manju\_SDXL测试'
os.makedirs(OUT, exist_ok=True)


def post(path, payload, timeout=30):
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def get(path, timeout=30):
    with urllib.request.urlopen(HOST + path, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def build(positive, negative, seed, w=1024, h=1024, steps=28, cfg=6.5):
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": positive, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": negative, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": steps, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "sdxltest", "images": ["8", 0]}},
    }


def run(name, positive, negative, seed=1234, **kw):
    wf = build(positive, negative, seed, **kw)
    print()
    print('=' * 74)
    print(name)
    print('  正:', positive[:150])
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败:', r)
        return None
    # 轮询
    for _ in range(600):
        time.sleep(2)
        try:
            h = get('/history/%s' % pid)
        except Exception:
            continue
        if pid in h:
            outs = h[pid].get('outputs', {})
            imgs = outs.get('9', {}).get('images', [])
            if not imgs:
                print('  无输出图')
                return None
            info = imgs[0]
            q = urllib.parse.urlencode({'filename': info['filename'],
                                        'subfolder': info.get('subfolder', ''),
                                        'type': info.get('type', 'output')})
            dst = os.path.join(OUT, '%s.png' % name)
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            print('  ✅ %.0f 秒 -> %s' % (time.time() - t0, dst))
            return dst
        # 超时保护
    print('  ❌ 超时')
    return None


NEG = ("lowres, bad anatomy, bad hands, text, watermark, worst quality, "
       "low quality, jpeg artifacts, signature, multiple views, "
       "japanese room, tatami, modern room, bed, sofa, tiled floor, "
       "photo, photorealistic, 3d")

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "

if __name__ == '__main__':
    # 1) 双人：一男一女，各自外观
    run('01_two_people',
        STYLE + "(2people:1.2), one male one female, "
                "1boy with black spiky hair in jade green chinese hanfu on the left, "
                "1girl with brown low ponytail in beige hanfu on the right, "
                "ancient chinese room interior, mud walls, wooden beams, paper window, oil lamp, "
                "medium shot, waist up",
        NEG, seed=111)

    # 2) 室内空镜（检验是否还长床）
    run('02_empty_room',
        STYLE + "empty ancient chinese room, no people, mud walls, wooden beams, "
                "paper window, oil lamp on low wooden table, bare plank floor, "
                "snow falling outside, quiet atmosphere",
        NEG, seed=222)

    # 3) 脸特写（检验构图服从）
    run('03_closeup',
        STYLE + "close-up portrait, 1boy, black spiky hair, sharp eyes, masculine handsome face, "
                "dried blood on cheek, candlelight from the side, ancient chinese room background, "
                "head and shoulders only",
        NEG, seed=333)

    # 4) 死物：手托物件
    run('04_hands',
        STYLE + "close-up on hands, a pair of hands holding a needle and thread over a torn robe, "
                "oil lamp glow, low wooden table, ancient chinese room",
        NEG, seed=444)

    print()
    print('输出目录:', OUT)
