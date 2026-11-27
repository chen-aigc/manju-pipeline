# -*- coding: utf-8 -*-
"""重做参考图：实色、不透明、带淡场景背景，避免"半透明厚涂"被烙印

关键提示词：
    solid colors, opaque painting, flat coloring, clear outlines,
    no transparency, no glow overlay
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
OUT = r'D:\deepseek文件区\manju\_新参考图'
os.makedirs(OUT, exist_ok=True)

W, H, STEPS, CFG = 832, 1216, 28, 6.0

# 关键：压掉透明/发光，要求实色平涂
SOLID = ("solid colors, opaque painting, flat coloring, clear clean lineart, "
         "no transparency, no glow, no blur, sharp edges, well defined shapes")

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, "
       "extra person, three people, crowd, multiple views, two girls, "
       "translucent, faded colors, washed out, soft focus, blurry edges, "
       "glowing, light rays, bokeh, airbrushed, sketchy, rough lines")

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "

CHARS = [
    ('月白', 'girl',
     "1girl, solo, standing, facing viewer, neutral calm expression, "
     "brown hair, low ponytail, gentle brown eyes, "
     "beige hanfu, cross-collar robe, cream skirt, cloth sash, "
     "medium shot, upper body, front view, clearly visible face, "
     "simple wooden room background, wooden wall, soft even lighting"),
    ('林越', 'boy',
     "1boy, solo, standing, facing viewer, neutral calm expression, "
     "black hair, spiky hair, sharp eyes, masculine face, "
     "jade green chinese hanfu, white inner collar, cloth sash, "
     "medium shot, upper body, front view, clearly visible face, "
     "simple wooden room background, wooden wall, soft even lighting"),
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
              "inputs": {"filename_prefix": "newref", "images": ["8", 0]}},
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
                print('  出错:', str(st.get('messages'))[:200])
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
            print('  %-12s %.0f 秒' % (name, time.time() - t0))
            return dst
    return None


if __name__ == '__main__':
    print('=' * 72)
    print('重做角色参考图（实色平涂，每个角色 2 个候选）')
    print('=' * 72)
    for cname, kind, desc in CHARS:
        for k, seed in enumerate([880001, 880002], 1):
            run('%s_%d' % (cname, k), build(STYLE + SOLID + ", " + desc, seed))

    # 双人：同样加实色约束
    pair = ("2people, one girl one boy, exactly two people, "
            "a young woman with brown ponytail in beige hanfu on the left, "
            "a young man with black spiky hair in jade green hanfu on the right, "
            "both adults, same height, standing side by side, front view, calm expressions, "
            "medium shot, waist up, both faces clearly visible, "
            "simple wooden room background, soft even lighting")
    for k, seed in enumerate([880003, 880004], 1):
        run('双人_%d' % k, build(STYLE + SOLID + ", " + pair, seed))

    print()
    print('输出:', OUT)
