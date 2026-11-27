# -*- coding: utf-8 -*-
"""局部重绘（Inpainting）：构图锁死，只重绘脸

流程：
    ① 输入一张构图正确的图（原图）
    ② 生成蒙版：只圈住人脸区域（白=重绘，黑=保留）
    ③ VAEEncodeForInpaint + IP-Adapter → 只重绘蒙版区
    ④ 输出：构图不变，脸变成目标角色

关键：
    · denoise 0.65~0.80（太低换不动脸，太高会破坏周围）
    · IP-Adapter 权重可以给足（因为只作用于蒙版区）
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image, ImageDraw, ImageFilter

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
OUT = r'D:\deepseek文件区\manju\_局部重绘测试'
MASK_DIR = r'D:\deepseek文件区\manju\_蒙版'
CHARS = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
CROPS = r'D:\deepseek文件区\manju\_裁脸参考图'
os.makedirs(OUT, exist_ok=True)
os.makedirs(MASK_DIR, exist_ok=True)

W, H, STEPS, CFG = 832, 1216, 26, 6.5

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, detailed face, detailed eyes"

NEG = ("lowres, bad anatomy, bad hands, extra fingers, decomposed, faceless, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "extra person, three people, crowd, multiple views")


def make_mask(size, box, blur=12):
    """生成蒙版：白=重绘区域，黑=保留"""
    m = Image.new('L', size, 0)
    d = ImageDraw.Draw(m)
    d.ellipse(box, fill=255)
    if blur:
        m = m.filter(ImageFilter.GaussianBlur(blur))
    return m


def save_mask_gray(size, box, path, blur=12):
    """把蒙版存成灰度 PNG（ComfyUI 的 ImageToMask 会读红色通道）"""
    m = make_mask(size, box, blur)
    rgb = Image.merge('RGB', (m, m, m))
    rgb.save(path)
    return path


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
                  ref_name=None, ipa_weight=0.85, denoise=0.72,
                  grow=8):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "50": {"class_type": "LoadImage",
               "inputs": {"image": image_name, "upload": "image"}},
        "51": {"class_type": "LoadImage",
               "inputs": {"image": mask_name, "upload": "image"}},
        "52": {"class_type": "ImageToMask",
               "inputs": {"image": ["51", 0], "channel": "red"}},
        "53": {"class_type": "GrowMask",
               "inputs": {"mask": ["52", 0], "expand": grow,
                          "tapered_corners": True}},
        "54": {"class_type": "VAEEncodeForInpaint",
               "inputs": {"pixels": ["50", 0], "vae": ["4", 2],
                          "mask": ["53", 0], "grow_mask_by": 6}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
    }

    model_ref = ["4", 0]
    if ref_name:
        wf["10"] = {"class_type": "IPAdapterModelLoader",
                    "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}}
        wf["11"] = {"class_type": "CLIPVisionLoader",
                    "inputs": {"clip_name": "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"}}
        wf["12"] = {"class_type": "LoadImage",
                    "inputs": {"image": ref_name, "upload": "image"}}
        wf["13"] = {"class_type": "IPAdapterAdvanced",
                    "inputs": {"weight": ipa_weight, "weight_type": "linear",
                               "combine_embeds": "concat",
                               "start_at": 0.0, "end_at": 1.0,
                               "embeds_scaling": "V only",
                               "model": ["4", 0], "ipadapter": ["10", 0],
                               "image": ["12", 0], "clip_vision": ["11", 0]}}
        model_ref = ["13", 0]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": denoise, "model": model_ref,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["54", 0]}}
    wf["8"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "inpaint", "images": ["8", 0]}}
    return wf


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
            print('  %-16s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    # 原图：用分区构图生成的那张"全身但脸不像"的图
    SRC_IMG = r'D:\deepseek文件区\manju\_权重扫描\W1_ipa045.png'
    if not os.path.exists(SRC_IMG):
        print('找不到原图:', SRC_IMG)
        sys.exit(1)

    im = Image.open(SRC_IMG).convert('RGB')
    w, h = im.size
    print('原图尺寸:', w, 'x', h)

    # 原图里人物大致在中间，头在 y≈15%~30%
    # 单人全身图：头大约在 (0.40~0.60) x, (0.13~0.28) y
    head_box = (int(w * 0.40), int(h * 0.12), int(w * 0.60), int(h * 0.30))
    print('人脸蒙版区域:', head_box)

    mask_p = save_mask_gray((w, h), head_box,
                            os.path.join(MASK_DIR, 'face_wide.png'), blur=14)
    mask_up = upload(mask_p, 'mask_face_wide.png').get('name', 'mask_face_wide.png')
    img_up = upload(SRC_IMG, 'src_wide.png').get('name', 'src_wide.png')

    # 参考图：裁脸后的月白
    ref_p = os.path.join(CROPS, 'head_月白_2.png')
    ref_up = upload(ref_p, 'head_月白_2.png').get('name', 'head_月白_2.png')
    ly_p = os.path.join(CROPS, 'head_林越_2.png')
    ly_up = upload(ly_p, 'head_林越_2.png').get('name', 'head_林越_2.png')

    print('蒙版:', mask_up, ' 原图:', img_up)
    print()

    print('=' * 72)
    print('局部重绘测试')
    print('=' * 72)

    YB_FACE = STYLE + ", 1girl, brown hair, low ponytail, gentle brown eyes, soft face, beige hanfu collar, front view face"
    LY_FACE = STYLE + ", 1boy, black spiky hair, sharp eyes, masculine face, jade green hanfu collar, front view face"

    for k, (name, ref, pos, dn) in enumerate([
        ('I1_月白_d072', ref_up, YB_FACE, 0.72),
        ('I2_月白_d085', ref_up, YB_FACE, 0.85),
        ('I3_林越_d072', ly_up, LY_FACE, 0.72),
    ]):
        wf = build_inpaint(img_up, mask_up, pos, NEG, 810001 + k,
                           ref_name=ref, ipa_weight=0.85, denoise=dn)
        run(name, wf)

    print()
    print('输出:', OUT)
