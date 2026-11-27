# -*- coding: utf-8 -*-
"""B 方案：为不同景别分别制作参考图

命名约定（放在 chars 目录）：
    月白_2.png            → 中景/近景/特写（默认）
    月白_full.png         → 远景/全身
    林越_2.png            → 中景/近景/特写
    林越_full.png         → 远景/全身
    双人_月白林越.png      → 双人中景/近景
    双人_full.png         → 双人远景

按镜头类型选：
    远景 / 过肩 → *_full.png
    中景 / 近景 / 特写 → 默认图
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
OUT = r'D:\deepseek文件区\manju\_全身参考图'
os.makedirs(OUT, exist_ok=True)

W, H, STEPS, CFG = 832, 1216, 28, 6.0

SOLID = ("solid colors, opaque painting, flat coloring, clear clean lineart, "
         "no transparency, no glow, sharp edges")

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, "
       "extra person, three people, crowd, multiple views, two girls, "
       "translucent, faded colors, washed out, blurry edges, glowing, "
       "cropped legs, cut off feet, close-up, portrait, headshot, bust shot")

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "

# 关键：FULL BODY + 全身可见，这是解决构图偏紧的核心
FULLBODY = ("(full body:1.3), standing pose, head to toe, "
            "entire figure visible, feet visible, standing upright")

CHARS = [
    ('月白_full',
     "1girl, solo, facing viewer, neutral calm expression, "
     "brown hair, low ponytail, beige hanfu, cross-collar robe, cream skirt, cloth sash, "
     "standing on wooden floor, simple wooden room background"),
    ('林越_full',
     "1boy, solo, facing viewer, neutral calm expression, "
     "black hair, spiky hair, sharp eyes, "
     "jade green chinese hanfu, white inner collar, cloth sash, "
     "standing on wooden floor, simple wooden room background"),
    ('双人_full',
     "(2people:1.3), exactly two people, one girl one boy, "
     "a young woman with brown ponytail in beige hanfu standing on the left, "
     "a young man with black spiky hair in jade green hanfu standing on the right, "
     "both adults, both full body, standing side by side, full figures visible, "
     "simple wooden room background"),
]


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def build(pos, seed, w=832, h=1216):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0,
                         "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "full", "images": ["8", 0]}},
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
            print('  %-14s %.0f 秒' % (name, time.time() - t0))
            return dst
    return None


if __name__ == '__main__':
    print('=' * 72)
    print('生成全身参考图（远景/全身镜专用）')
    print('=' * 72)
    for cname, desc in CHARS:
        # 用更宽的画布，更容易出全身
        run(cname, build(STYLE + SOLID + ", " + FULLBODY + ", " + desc, 990001, w=896, h=1344))
    print()
    print('输出:', OUT)
