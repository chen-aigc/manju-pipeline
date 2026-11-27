# -*- coding: utf-8 -*-
"""正式流程：分区构图 → 自动检测人脸 → 局部重绘换脸

这是本次探索得出的可用方案，参数来自 v2 实验（V1 效果最好）。

用法：
    python 出图流程.py            # 跑全部 40 镜
    python 出图流程.py 6 12 21    # 只跑指定镜头

流程：
    阶段 1  分区构图出图（构图锁定，人物占指定区域）
    阶段 2  动漫脸检测，生成蒙版
    阶段 3  局部重绘换脸（denoise 0.85 + IP-Adapter 0.95）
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
OUT = os.path.join(BASE, '_正式出图')
CROPS = os.path.join(BASE, '_裁脸参考图')
META = os.path.join(BASE, 'projects', '断剑月白', 'chapter_001', 'script_优化版2.json')
os.makedirs(OUT, exist_ok=True)

W, H = 832, 1216
STEPS, CFG = 26, 6.5

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, detailed face, detailed eyes"
SOLID = "solid colors, opaque painting, clear lineart"

SCENE = ("old chinese room, mud walls, wooden beams, paper window, "
         "low wooden table, warm lamplight, interior, detailed background")

NEG = ("lowres, bad anatomy, bad hands, extra fingers, decomposed, faceless, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, "
       "extra person, three people, crowd, multiple views")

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


def make_mask(w, h, faces, expand=0.35, blur=16):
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


def _add_ipadapter(wf, ref_name, weight=0.95):
    wf["10"] = {"class_type": "IPAdapterModelLoader",
                "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}}
    wf["11"] = {"class_type": "CLIPVisionLoader",
                "inputs": {"clip_name": "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"}}
    wf["12"] = {"class_type": "LoadImage",
                "inputs": {"image": ref_name, "upload": "image"}}
    wf["13"] = {"class_type": "IPAdapterAdvanced",
                "inputs": {"weight": weight, "weight_type": "linear",
                           "combine_embeds": "concat",
                           "start_at": 0.0, "end_at": 1.0,
                           "embeds_scaling": "V only",
                           "model": ["4", 0], "ipadapter": ["10", 0],
                           "image": ["12", 0], "clip_vision": ["11", 0]}}
    return ["13", 0]


def build_layout(pos_person, neg, seed, region=(0.18, 0.0, 0.64, 1.0),
                 bg_strength=0.90, ref_name=None, ipa_weight=0.45):
    """阶段 1：分区构图（IP-Adapter 权重压到 0.45 以保证全身构图）"""
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
        "tB": {"class_type": "CLIPTextEncode",
               "inputs": {"text": "%s, %s, %s, no people" % (STYLE, SOLID, SCENE),
                          "clip": ["4", 1]}},
        "aB": {"class_type": "ConditioningSetAreaPercentage",
               "inputs": {"conditioning": ["tB", 0], "width": 1.0, "height": 1.0,
                          "x": 0.0, "y": 0.0, "strength": bg_strength}},
        "tP": {"class_type": "CLIPTextEncode",
               "inputs": {"text": "%s, %s" % (STYLE, pos_person), "clip": ["4", 1]}},
        "aP": {"class_type": "ConditioningSetAreaPercentage",
               "inputs": {"conditioning": ["tP", 0],
                          "width": region[2], "height": region[3],
                          "x": region[0], "y": region[1], "strength": 1.0}},
        "m1": {"class_type": "ConditioningCombine",
               "inputs": {"conditioning_1": ["aB", 0], "conditioning_2": ["aP", 0]}},
    }
    model_ref = _add_ipadapter(wf, ref_name, ipa_weight) if ref_name else ["4", 0]
    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["m1", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "layout", "images": ["8", 0]}}
    return wf


def build_inpaint(image_name, mask_name, pos, neg, seed, ref_name,
                  ipa_weight=0.95, denoise=0.85, grow=10):
    """阶段 3：局部重绘换脸"""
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
              "inputs": {"filename_prefix": "final", "images": ["8", 0]}},
    }


def run(name, wf, outdir):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败: ' + str(r)[:150]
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
            os.makedirs(outdir, exist_ok=True)
            dst = os.path.join(outdir, name + '.png')
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            return dst, round(time.time() - t0, 1)
    return None, '超时'


CHAR_LOOK = {
    '月白': ("1girl, solo, brown hair, low ponytail, beige hanfu, "
             "standing, full body, head to toe, facing viewer"),
    '林越': ("1boy, solo, black spiky hair, jade green hanfu, "
             "standing, full body, head to toe, facing viewer"),
}


def main():
    shots = json.load(open(META, encoding='utf-8'))['shots']
    want = set(int(x) for x in sys.argv[1:]) if len(sys.argv) > 1 else None

    yb = upload(os.path.join(CROPS, 'head_月白_2.png'), 'yb_f.png')['name']
    ly = upload(os.path.join(CROPS, 'head_林越_2.png'), 'ly_f.png')['name']
    ref_map = {'月白': (yb, os.path.join(CROPS, 'head_月白_2.png')),
               '林越': (ly, os.path.join(CROPS, 'head_林越_2.png'))}

    # 阶段 1 参考图也要上传（全身构图用低权重）
    stage1 = os.path.join(BASE, '_stage1')
    print('=' * 74)
    print('正式出图：分区构图 → 检测人脸 → 局部重绘')
    print('=' * 74)

    done, failed = 0, []
    for s in shots:
        idx = s['index']
        if want and idx not in want:
            continue
        chars = [str(c).strip() for c in (s.get('characters') or [])]
        if not chars:
            print('#%-2d 空镜跳过（无人物）' % idx)
            continue
        cname = chars[0]
        if cname not in CHAR_LOOK:
            print('#%-2d 未知角色 %s，跳过' % (idx, cname))
            continue

        ref_up, ref_path = ref_map[cname]
        seed = 20261030 + idx * 7919

        # 阶段 1
        print('[#%-2d] %-6s %-4s ↓阶段1 构图' % (idx, cname, s['shot_type']))
        wf1 = build_layout(CHAR_LOOK[cname], NEG, seed, ref_name=ref_up, ipa_weight=0.45)
        p1, info = run('s%02d_1layout' % idx, wf1, stage1)
        if not p1:
            print('        阶段1失败:', str(info)[:100])
            failed.append((idx, 'stage1', info))
            continue
        print('        构图 %.0fs -> %s' % (info, os.path.basename(p1)))

        # 阶段 2：检测人脸
        faces, size = detect_faces(p1)
        if not faces:
            print('        未检出人脸，跳过重绘')
            failed.append((idx, 'noface', ''))
            continue

        w, h = size
        mask = make_mask(w, h, faces, expand=0.35, blur=16)
        mp = os.path.join(stage1, 'm%02d.png' % idx)
        Image.merge('RGB', (mask, mask, mask)).save(mp)
        mask_up = upload(mp, 'm%02d.png' % idx)['name']

        # 阶段 3：重绘
        print('        检出 %d 张脸 ↓阶段3 换脸' % len(faces))
        FACE_POS = (STYLE + ',' + CHAR_LOOK[cname].split(',')[0] +
                    ", detailed face, looking at viewer")
        wf3 = build_inpaint(upload(p1, 'in%02d.png' % idx)['name'], mask_up,
                            FACE_POS, NEG, seed + 1, ref_up, 0.95, 0.85)
        p3, info3 = run('s%02d' % idx, wf3, OUT)
        if p3:
            print('        完成 %.0fs' % info3)
            done += 1
        else:
            print('        重绘失败:', str(info3)[:100])
            failed.append((idx, 'stage3', info3))

    print()
    print('=' * 74)
    print('完成 %d 镜，失败 %d 镜' % (done, len(failed)))
    for f in failed:
        print('   #%s %s %s' % (f[0], f[1], str(f[2])[:60]))
    print('输出:', OUT)


if __name__ == '__main__':
    main()
