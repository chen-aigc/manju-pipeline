# -*- coding: utf-8 -*-
"""局部重绘 v2：用动漫脸检测器自动定位蒙版"""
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
OUT = r'D:\deepseek文件区\manju\_重绘v2'
MASK_DIR = r'D:\deepseek文件区\manju\_蒙版'
CROPS = r'D:\deepseek文件区\manju\_裁脸参考图'
os.makedirs(OUT, exist_ok=True)
os.makedirs(MASK_DIR, exist_ok=True)

STEPS, CFG = 26, 6.5
STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, detailed face, detailed eyes"
NEG = ("lowres, bad anatomy, bad hands, extra fingers, decomposed, faceless, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "extra person, three people, crowd, multiple views, blank face")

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


def make_mask(w, h, faces, expand=0.35, blur=16):
    """以检测框为中心做椭圆蒙版，向外扩张 expand 倍"""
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
                  ref_name, ipa_weight=0.95, denoise=0.85, grow=10):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "50": {"class_type": "LoadImage", "inputs": {"image": image_name, "upload": "image"}},
        "51": {"class_type": "LoadImage", "inputs": {"image": mask_name, "upload": "image"}},
        "52": {"class_type": "ImageToMask", "inputs": {"image": ["51", 0], "channel": "red"}},
        "53": {"class_type": "GrowMask",
               "inputs": {"mask": ["52", 0], "expand": grow, "tapered_corners": True}},
        "54": {"class_type": "VAEEncodeForInpaint",
               "inputs": {"pixels": ["50", 0], "vae": ["4", 2],
                          "mask": ["53", 0], "grow_mask_by": 6}},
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
                          "start_at": 0.0, "end_at": 1.0,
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
              "inputs": {"filename_prefix": "ip2", "images": ["8", 0]}},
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
    # 原图：分区构图出的全身图，脸不对
    SRC = r'D:\deepseek文件区\manju\_权重扫描\W1_ipa045.png'

    faces, size = detect_faces(SRC)
    print('原图:', os.path.basename(SRC), size)
    print('检出脸:', faces)
    if not faces:
        print('未检出脸，退出')
        sys.exit(1)

    w, h = size
    mask = make_mask(w, h, faces, expand=0.55, blur=18)
    mask_path = os.path.join(MASK_DIR, 'auto_mask.png')
    Image.merge('RGB', (mask, mask, mask)).save(mask_path)
    print('蒙版已生成:', mask_path)

    mask_up = upload(mask_path, 'auto_mask.png').get('name', 'auto_mask.png')
    img_up = upload(SRC, 'src_v2.png').get('name', 'src_v2.png')
    yb = upload(os.path.join(CROPS, 'head_月白_2.png'), 'yb_face.png').get('name', 'yb_face.png')
    ly = upload(os.path.join(CROPS, 'head_林越_2.png'), 'ly_face.png').get('name', 'ly_face.png')

    print()
    print('=' * 72)
    print('局部重绘 v2（自动蒙版）')
    print('=' * 72)

    YB_P = STYLE + ", 1girl, brown hair, low ponytail, gentle brown eyes, soft face, beige hanfu collar"
    LY_P = STYLE + ", 1boy, black spiky hair, sharp eyes, masculine face, jade green hanfu collar"

    TESTS = [
        ('V1_月白_d085', yb, YB_P, 0.85, 0.95),
        ('V2_月白_d095', yb, YB_P, 0.95, 0.95),
        ('V3_林越_d085', ly, LY_P, 0.85, 0.95),
    ]
    for k, (name, ref, pos, dn, ipa) in enumerate(TESTS):
        wf = build_inpaint(img_up, mask_up, pos, NEG, 820001 + k,
                           ref_name=ref, ipa_weight=ipa, denoise=dn)
        run(name, wf)

    print()
    print('输出:', OUT)
