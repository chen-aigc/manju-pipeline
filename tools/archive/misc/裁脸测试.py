# -*- coding: utf-8 -*-
"""方案①：裁脸参考图 + style transfer 权重类型

两个改动一起上：
    A. 参考图裁成"只有头肩"，从源头切断构图泄漏
    B. weight_type 用 style transfer，只迁移风格不迁移构图
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
OUT = r'D:\deepseek文件区\manju\_裁脸测试'
CROP_DIR = r'D:\deepseek文件区\manju\_裁脸参考图'
CHARS = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
os.makedirs(OUT, exist_ok=True)
os.makedirs(CROP_DIR, exist_ok=True)

W, H, STEPS, CFG = 832, 1216, 26, 6.0

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "
SOLID = "solid colors, opaque painting, clear lineart"

NEG = ("lowres, bad anatomy, bad hands, extra fingers, decomposed, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, "
       "extra person, three people, crowd, multiple views, two girls, "
       # 反向压大头构图
       "(close-up:1.4), (portrait:1.4), (headshot:1.4), (bust shot:1.4), "
       "(face fills frame:1.3)")


def crop_frame(src, dst, top_ratio=0.04, height_ratio=0.42,
               left_ratio=0.20, width_ratio=0.60):
    """从参考图里裁出头肩区域（去掉身体，避免构图泄漏）"""
    im = Image.open(src).convert('RGB')
    w, h = im.size
    box = (int(w * left_ratio), int(h * top_ratio),
           int(w * (left_ratio + width_ratio)),
           int(h * (top_ratio + height_ratio)))
    im.crop(box).save(dst)
    return dst


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def upload(src, name):
    with open(src, 'rb') as f:
        content = f.read()
    boundary = '----WebKitFormBoundary7MA4YWxkTrZu0gW'
    body = b''
    body += ('--%s\r\n' % boundary).encode()
    body += ('Content-Disposition: form-data; name="image"; filename="%s"\r\n'
             % name).encode()
    body += b'Content-Type: image/png\r\n\r\n' + content + b'\r\n'
    body += ('--%s\r\n' % boundary).encode()
    body += b'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
    body += ('--%s--\r\n' % boundary).encode()
    req = urllib.request.Request(
        HOST + '/upload/image', data=body,
        headers={'Content-Type': 'multipart/form-data; boundary=%s' % boundary})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def build(pos, neg, seed, ref_name, weight=0.60, wtype="style transfer",
          end_at=0.75):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
        "10": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}},
        "11": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"}},
        "12": {"class_type": "LoadImage",
               "inputs": {"image": ref_name, "upload": "image"}},
        "13": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": weight, "weight_type": wtype,
                          "combine_embeds": "concat",
                          "start_at": 0.0, "end_at": end_at,
                          "embeds_scaling": "V only",
                          "model": ["4", 0], "ipadapter": ["10", 0],
                          "image": ["12", 0], "clip_vision": ["11", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["13", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "crop", "images": ["8", 0]}},
    }


def run(name, wf):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败', str(r)[:220])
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
            print('  %-16s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    # 1) 裁出"头肩"参考图
    crops = {}
    for f in os.listdir(CHARS):
        if f.endswith('.png') and not f.startswith('_'):
            src = os.path.join(CHARS, f)
            dst = os.path.join(CROP_DIR, 'head_' + f)
            crop_frame(src, dst)
            crops[f] = upload(dst, 'head_' + f).get('name', 'head_' + f)
    # 双人图裁成只取中间两人的头部区域
    pw = os.path.join(CHARS, '双人_月白林越.png')
    if os.path.exists(pw):
        dst = os.path.join(CROP_DIR, 'head_pair.png')
        crop_frame(pw, dst, top_ratio=0.02, height_ratio=0.40,
                   left_ratio=0.15, width_ratio=0.70)
        crops['双人'] = upload(dst, 'head_pair.png').get('name', 'head_pair.png')

    print('裁脸参考图:', list(crops.keys()))
    print()

    yb = crops.get('月白_2.png') or crops.get('月白_1.png')
    ly = crops.get('林越_2.png')
    pr = crops.get('双人')

    print('=' * 72)
    print('裁脸 + style transfer 测试')
    print('=' * 72)

    TESTS = [
        ('C1_style_transfer', yb, "style transfer", 0.60,
         "1girl, (full body:1.3), standing, head to toe, entire figure visible, "
         "inside an old chinese room, mud walls, wooden beams, paper window, wide shot"),
        ('C2_linear_crop', yb, "linear", 0.60,
         "1girl, (full body:1.3), standing, head to toe, entire figure visible, "
         "inside an old chinese room, mud walls, wooden beams, paper window, wide shot"),
        ('C3_style_medium', yb, "style transfer", 0.60,
         "1girl, medium shot, waist up, inside an old chinese room, warm lamplight"),
        ('C4_style_pair', pr, "style transfer", 0.55,
         "2people, one girl one boy, medium shot, inside an old chinese room, warm lamplight"),
    ]
    for k, (name, ref, wtype, wgt, desc) in enumerate(TESTS):
        if not ref:
            print('  跳过', name, '（缺参考图）')
            continue
        wf = build(STYLE + SOLID + ", " + desc, NEG, 780001 + k, ref,
                   weight=wgt, wtype=wtype)
        run(name, wf)

    print()
    print('输出:', OUT)
