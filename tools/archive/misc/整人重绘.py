# -*- coding: utf-8 -*-
"""整人重绘：蒙版覆盖整个人，用大区域重绘画出完整人物

与之前"只圈脸"的区别：
    圈脸   → 区域太小，信息不足 → 画崩
    圈全身 → 区域够大，有空间画好五官/服装/姿态
            构图仍由原图锁定（蒙版位置固定不动）

流程：
    ① 分区构图出图（全身、位置对）
    ② 用人形蒙版（椭圆覆盖整个人）→ 重绘
    ③ IP-Adapter 锁长相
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
BASE = r'D:\deepseek文件区\manju'
OUT = os.path.join(BASE, '_膝上重绘')
CROPS = os.path.join(BASE, '_裁脸参考图')
CHARS = os.path.join(BASE, 'projects', '断剑月白', 'chapter_001', 'chars')
os.makedirs(OUT, exist_ok=True)

W, H = 832, 1216
STEPS, CFG = 28, 7.0

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style"
SOLID = "solid colors, opaque painting, clear lineart, detailed face, detailed eyes"

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed, faceless, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "extra person, three people, crowd, multiple views, blurry, sketch")

_cascade = cv2.CascadeClassifier(FACE_MODEL)


def detect_faces(path, min_size=40):
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        return [], None
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = _cascade.detectMultiScale(gray, scaleFactor=1.08,
                                      minNeighbors=4, minSize=(min_size, min_size))
    return [tuple(int(v) for v in f) for f in faces], (w, h)


def make_body_mask(w, h, faces, head_to_foot=6.2, width_factor=3.2, blur=20):
    """以检测到的头为基准，向下延伸成整个人形蒙版

    头高 (fh) → 身高 ≈ fh * head_to_foot
    身宽 ≈ fw * width_factor
    """
    m = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(m)
    for (x, y, fw, fh) in faces:
        cx = x + fw / 2
        top = y - fh * 0.15
        bottom = y + fh * head_to_foot
        half_w = fw * width_factor / 2
        # 用圆角矩形近似人形（上窄下宽）
        d.rounded_rectangle([cx - half_w, top, cx + half_w, bottom],
                            radius=int(fw * 0.4), fill=255)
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


def build(img_name, mask_name, pos, neg, seed, ref_name,
          ipa_weight=0.75, denoise=0.90, grow=6):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "50": {"class_type": "LoadImage", "inputs": {"image": img_name, "upload": "image"}},
        "51": {"class_type": "LoadImage", "inputs": {"image": mask_name, "upload": "image"}},
        "52": {"class_type": "ImageToMask", "inputs": {"image": ["51", 0], "channel": "red"}},
        "53": {"class_type": "GrowMask",
               "inputs": {"mask": ["52", 0], "expand": grow, "tapered_corners": False}},
        "54": {"class_type": "VAEEncodeForInpaint",
               "inputs": {"pixels": ["50", 0], "vae": ["4", 2],
                          "mask": ["53", 0], "grow_mask_by": 8}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
        "10": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}},
        "11": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"}},
        "12": {"class_type": "LoadImage", "inputs": {"image": ref_name, "upload": "image"}},
        "13": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": ipa_weight, "weight_type": "linear",
                          "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0,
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
              "inputs": {"filename_prefix": "body", "images": ["8", 0]}},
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
    SRC = os.path.join(BASE, '_stage1', 's09_1layout.png')
    if not os.path.exists(SRC):
        # 备用：用之前的全身图
        SRC = os.path.join(BASE, '_权重扫描', 'W1_ipa045.png')
    print('原图:', os.path.basename(SRC))

    faces, size = detect_faces(SRC)
    print('检出脸:', faces)
    if not faces:
        print('未检出，退出')
        sys.exit(1)
    w, h = size

    # 生成整人蒙版（两档）
    masks = {}
    for tag, (htf, wf_) in [('knee', (3.2, 3.0)), ('waist', (2.2, 2.9)), ('wide', (6.4, 3.4))]:
        m = make_body_mask(w, h, faces, head_to_foot=htf, width_factor=wf_, blur=22)
        p = os.path.join(OUT, 'mask_%s.png' % tag)
        Image.merge('RGB', (m, m, m)).save(p)
        masks[tag] = upload(p, 'mask_%s.png' % tag).get('name', 'mask_%s.png' % tag)
        print('蒙版 %s (身高=%d头, 宽=%.1f头)' % (tag, htf, wf_))

    img_up = upload(SRC, 'src_body.png').get('name', 'src_body.png')
    yb = upload(os.path.join(CROPS, 'head_月白_2.png'), 'yb_b.png').get('name', 'yb_b.png')

    YB_FULL = (STYLE + ", " + SOLID + ", "
               "1girl, solo, brown hair, low ponytail, gentle brown eyes, "
               "beige hanfu, cross-collar robe, cream skirt, cloth sash, "
               "standing, full body, head to toe, feet visible, facing viewer, "
               "serene expression, arms at sides")

    print()
    print('=' * 72)
    print('整人重绘测试')
    print('=' * 72)

    TESTS = [
        ('K1_knee_d090', masks['knee'], 0.90, 0.78),
        ('K2_waist_d090', masks['waist'], 0.90, 0.78),
        ('K3_knee_d080', masks['knee'], 0.80, 0.80),
        ('K4_waist_d085', masks['waist'], 0.85, 0.80),
    ]
    for k, (name, mask, dn, ipa) in enumerate(TESTS):
        wf = build(img_up, mask, YB_FULL, NEG, 840001 + k, yb,
                   ipa_weight=ipa, denoise=dn)
        run(name, wf)

    print()
    print('输出:', OUT)
