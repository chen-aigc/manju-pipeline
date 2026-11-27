# -*- coding: utf-8 -*-
"""风格对比：日系截图感 vs 现在的中式古风

从 MV 里抽出典型帧，分析其视觉特征，
然后生成对应的候选风格供选择。
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')
from PIL import Image, ImageDraw, ImageFont

HERE = r'D:\deepseek文件区\manju'
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(HERE, 'tools'))

import SD15完整管线 as P

HOST = P.HOST
OUT = os.path.join(HERE, '_风格对比')
WORK = os.path.join(HERE, '_风格骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768

# 三种风格配置
STYLES = [
    ("S1_当前古风", 0.45,
     "masterpiece, best quality, anime style, clean lineart, solid colors, "
     "opaque painting, vivid colors, ancient chinese, chinese hanfu",
     "japanese kimono, modern"),

    ("S2_日系截图", 0.20,
     "masterpiece, best quality, anime screencap, anime style, "
     "cinematic still, film grain, dramatic lighting, "
     "high contrast, moody atmosphere, 2d animation frame",
     "japanese clothing only, modern clothes, photo, 3d"),

    ("S3_黑白电影感", 0.20,
     "masterpiece, best quality, anime style, monochrome, black and white, "
     "high contrast, film grain, cinematic still, "
     "dramatic chiaroscuro lighting, 2d animation frame",
     "colorful, saturated, photo, 3d"),

    ("S4_黑白加彩色点缀", 0.20,
     "masterpiece, best quality, anime style, monochrome with selective color, "
     "black and white base with warm color accent, film grain, "
     "high contrast, cinematic, 2d animation frame",
     "fully colorful, photo, 3d"),
]

NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "(green hair:1.4), (feminine:1.3), (sword:1.2), (fan:1.2), holding object, "
       "(2people:1.4), (two people:1.4)")

POS_BASE = ("(1boy:1.3), (male:1.3), solo, young man, "
            "(black hair:1.5), short spiky black hair, sharp eyes, "
            "masculine jawline, (jade green hanfu:1.3), cross-collar robe, "
            "white inner collar, cloth sash, "
            "standing, upper body, medium shot, facing viewer, "
            "ancient chinese room, wooden wall, paper window")


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def upload_file(src, name):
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


def build(pos, neg, seed, lora_w, ref_name=None, ipa_w=0.60):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": P.CKPT}},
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

    if ref_name:
        wf["10"] = {"class_type": "IPAdapterModelLoader",
                    "inputs": {"ipadapter_file": P.IPADAPTER}}
        wf["11"] = {"class_type": "CLIPVisionLoader",
                    "inputs": {"clip_name": P.CLIP_VISION}}
        wf["12"] = {"class_type": "LoadImage",
                    "inputs": {"image": ref_name, "upload": "image"}}
        wf["13"] = {"class_type": "IPAdapterAdvanced",
                    "inputs": {"weight": ipa_w, "weight_type": "linear",
                               "combine_embeds": "concat",
                               "start_at": 0.0, "end_at": 0.70,
                               "embeds_scaling": "V only",
                               "model": model_ref, "ipadapter": ["10", 0],
                               "image": ["12", 0], "clip_vision": ["11", 0]}}
        model_ref = ["13", 0]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 28, "cfg": 7.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "sty", "images": ["8", 0]}}
    return wf


def run(name, wf):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败'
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
                                          str(m[1].get('exception_message'))[:120])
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
    print('风格对比：4 种方案')
    print('=' * 74)

    ref_path = os.path.join(LIB, '林越', '01_front.png')
    ref = upload_file(ref_path, 'ly_v3.png')['name'] if os.path.exists(ref_path) else None
    print('参考图:', '林越/01_front.png' if ref else '无')

    for k, (name, lora_w, style_words, extra_neg) in enumerate(STYLES):
        pos = "%s, %s" % (style_words, POS_BASE)
        neg = "%s, %s" % (NEG, extra_neg)
        wf = build(pos, neg, 20262401, lora_w, ref_name=ref)
        p, info = run(name, wf)
        print('  %-16s LoRA %.2f  %s' % (name, lora_w, ('%.0fs' % info) if p else 'FAIL'))

    print()
    print('输出:', OUT)
