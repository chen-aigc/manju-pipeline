# -*- coding: utf-8 -*-
"""局部重绘 v3：收紧蒙版 + 降低 denoise

修正：
    ① expand 0.55 → 0.15（只圈脸，不碰头发）
    ② denoise 0.85 → 0.55~0.75（保留原图结构，只换五官）
    ③ grow_mask 10 → 3（减少边缘破坏）
    ④ 提示词写死"保留原发型"
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
FACE_MODEL = r'D:\ComfyUI\face_models\lbpcascade_animeface.xml'
OUT = r'D:\deepseek文件区\manju\_重绘v3'
MASK_DIR = r'D:\deepseek文件区\manju\_蒙版'
CROPS = r'D:\deepseek文件区\manju\_裁脸参考图'
os.makedirs(OUT, exist_ok=True)
os.makedirs(MASK_DIR, exist_ok=True)

STEPS, CFG = 28, 7.0
STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, detailed face, detailed eyes, sharp focus"
NEG = ("lowres, bad anatomy, bad hands, bad eyes, deformed face, faceless, "
       "blank face, no eyes, extra person, multiple views, "
       "watermark, text, signature, photo, photorealistic, 3d render, "
       "different hairstyle, hair color change, helmet hair")

_cascade = cv2.CascadeClassifier(FACE_MODEL)


def detect_faces(path, min_size=40, scale=1.08, neighbors=4):
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        return [], None
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = _cascade.detectMultiScale(gray, scaleFactor=scale,
                                      minNeighbors=neighbors,
                                      minSize=(min_size, min_size))
    return [tuple(int(v) for v in f) for f in faces], (w, h)


def make_mask(w, h, faces, expand=0.15, blur=8, inner_shrink=0.05):
    """紧贴脸部的椭圆蒙版"""
    m = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(m)
    for (x, y, fw, fh) in faces:
        cx, cy = x + fw / 2, y + fh / 2
        rw = fw * (1 + expand) / 2
        rh = fh * (1 + expand) / 2
        d.ellipse([cx - rw, cy - rh, cx + rw, cy + rh], fill=255)
    if blur:
        m = m.filter(ImageFilter.GaussianBlur(blur))
    return m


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


def build_inpaint(image_name, mask_name, pos, neg, seed,
                  ref_name, ipa_weight=0.95, denoise=0.65, grow=3):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "50": {"class_type": "LoadImage", "inputs": {"image": image_name, "upload": "image"}},
        "51": {"class_type": "LoadImage", "inputs": {"image": mask_name, "upload": "image"}},
        "52": {"class_type": "ImageToMask", "inputs": {"image": ["51", 0], "channel": "red"}},
        "53": {"class_type": "GrowMask",
               "inputs": {"mask": ["52", 0], "expand": grow, "tapered_corners": True}},
        "54": {"class_type": "VAEEncodeForInpaint",
               "inputs": {"pixels": ["50", 0], "vae": ["4", 2],
                          "mask": ["53", 0], "grow_mask_by": 4}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
        "10": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}},
        "11": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"}},
        "12": {"class_type": "LoadImage", "inputs": {"image": ref_name, "upload": "image"}},
        "13": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": ipa_weight, "weight_type": "linear",
                          "combine_embeds": "concat",
                          "start_at": 0.0, "end_at": 0.9,
                          "embeds_scaling": "V only",
                          "model": ["4", 0], "ipadapter": ["10", 0],
                          "image": ["12", 0], "clip_vision": ["11", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": denoise, "model": ["13", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["54", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "ip3", "images": ["8", 0]}},
    }


def run(name, wf):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败', str(r)[:250])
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
                for m in st.get('messages', []):
                    if m[0] == 'execution_error':
                        print('  错误:', m[1].get('node_type'),
                              str(m[1].get('exception_message'))[:200])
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
            print('  %-20s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    SRC = r'D:\deepseek文件区\manju\_权重扫描\W1_ipa045.png'
    faces, size = detect_faces(SRC)
    print('原图:', os.path.basename(SRC), size, ' 检出:', faces)
    if not faces:
        sys.exit(1)
    w, h = size

    # 三档蒙版松紧
    masks = {}
    for tag, expand in [('tight', 0.10), ('mid', 0.22)]:
        m = make_mask(w, h, faces, expand=expand, blur=8)
        p = os.path.join(MASK_DIR, 'auto_%s.png' % tag)
        Image.merge('RGB', (m, m, m)).save(p)
        masks[tag] = upload(p, 'auto_%s.png' % tag).get('name', 'auto_%s.png' % tag)
        print('蒙版 %s (expand=%.2f)' % (tag, expand))

    img_up = upload(SRC, 'src_v3.png').get('name', 'src_v3.png')
    yb = upload(os.path.join(CROPS, 'head_月白_2.png'), 'yb_f.png').get('name', 'yb_f.png')
    ly = upload(os.path.join(CROPS, 'head_林越_2.png'), 'ly_f.png').get('name', 'ly_f.png')

    YB_P = (STYLE + ", 1girl face, brown hair, low ponytail, gentle brown eyes, "
            "soft round face, beige hanfu collar, looking at viewer, serene expression")
    LY_P = (STYLE + ", 1boy face, black spiky hair, sharp eyes, thin eyebrow, "
            "masculine face, jade green hanfu collar, looking at viewer")

    print()
    print('=' * 72)
    print('局部重绘 v3（紧蒙版 + 低 denoise）')
    print('=' * 72)

    TESTS = [
        ('S1_tight_d060', yb, YB_P, masks['tight'], 0.60, 0.95),
        ('S2_tight_d075', yb, YB_P, masks['tight'], 0.75, 0.95),
        ('S3_mid_d065', yb, YB_P, masks['mid'], 0.65, 0.90),
        ('S4_林越_tight', ly, LY_P, masks['tight'], 0.70, 0.95),
    ]
    for k, (name, ref, pos, mask, dn, ipa) in enumerate(TESTS):
        wf = build_inpaint(img_up, mask, pos, NEG, 830001 + k,
                           ref_name=ref, ipa_weight=ipa, denoise=dn)
        run(name, wf)

    print()
    print('输出:', OUT)
