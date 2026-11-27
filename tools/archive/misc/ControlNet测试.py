# -*- coding: utf-8 -*-
"""ControlNet OpenPose + IP-Adapter 组合测试

工作流：
    CheckpointLoaderSimple
      ├→ IPAdapterAdvanced（管"长得像谁"）
      └→ CLIPTextEncode
    LoadImage(骨骼图) → ControlNetLoader → ControlNetApplyAdvanced（管"构图/大小/位置"）
    → KSampler
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, r'D:\deepseek文件区\manju\tools')
from 骨骼图 import pose_wide_single, pose_medium_single, pose_two_people, \
    draw_pose, draw_two_poses

import manju.config as config

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
CN_MODEL = 'controlnet-openpose-sdxl.safetensors'
OUT = r'D:\deepseek文件区\manju\_ControlNet测试'
CN_DIR = r'D:\deepseek文件区\manju\_骨骼图'
CHARS = config.CHARS_DIR
os.makedirs(OUT, exist_ok=True)

W, H = 832, 1216
STEPS, CFG = 26, 6.0

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "
SOLID = "solid colors, opaque painting, clear lineart"

NEG = ("lowres, bad anatomy, bad hands, extra fingers, decomposed, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, "
       "extra person, three people, crowd, multiple views, two girls")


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


def build_wf(pos, neg, seed, ref_name, pose_name, ipa_w=0.60, cn_strength=1.0):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
        # IP-Adapter：管长相
        "10": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}},
        "11": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"}},
        "12": {"class_type": "LoadImage",
               "inputs": {"image": ref_name, "upload": "image"}},
        "13": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": ipa_w, "weight_type": "linear",
                          "combine_embeds": "concat",
                          "start_at": 0.0, "end_at": 0.80,
                          "embeds_scaling": "V only",
                          "model": ["4", 0], "ipadapter": ["10", 0],
                          "image": ["12", 0], "clip_vision": ["11", 0]}},
        # ControlNet：管构图
        "20": {"class_type": "LoadImage",
               "inputs": {"image": pose_name, "upload": "image"}},
        "21": {"class_type": "ControlNetLoader",
               "inputs": {"control_net_name": CN_MODEL}},
        "22": {"class_type": "ControlNetApplyAdvanced",
               "inputs": {"strength": cn_strength,
                          "start_percent": 0.0, "end_percent": 0.85,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "control_net": ["21", 0], "image": ["20", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["13", 0],
                         "positive": ["22", 0], "negative": ["22", 1],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "cn", "images": ["8", 0]}},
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
            print('  %-12s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    # 1) 生成并上传骨骼图
    poses = {}
    for name, (pts, w, h) in [
        ('pose_wide', pose_wide_single()),
        ('pose_wide_left', pose_wide_single(cx=0.32)),
        ('pose_medium', pose_medium_single()),
    ]:
        p = os.path.join(CN_DIR, name + '.png')
        draw_pose(pts, w, h, p)
        poses[name] = upload(p, name + '.png').get('name', name + '.png')

    pts2, w, h = pose_two_people()
    p2 = os.path.join(CN_DIR, 'pose_two.png')
    draw_two_poses(pts2, w, h, p2)
    poses['pose_two'] = upload(p2, 'pose_two.png').get('name', 'pose_two.png')

    # 2) 上传角色参考图
    refs = {}
    for f in os.listdir(CHARS):
        if f.endswith('.png') and not f.startswith('_') and '_' in f and not f.startswith('双人'):
            refs[f] = upload(os.path.join(CHARS, f), 'refc_' + f).get('name', 'refc_' + f)
    print('骨骼图:', list(poses.keys()))
    print('角色参考:', list(refs.keys()))
    print()

    yb = [v for k, v in refs.items() if k.startswith('月白')][0]
    ly = [v for k, v in refs.items() if k.startswith('林越')][0]

    print('=' * 72)
    print('ControlNet OpenPose + IP-Adapter 测试')
    print('=' * 72)

    TESTS = [
        ('T1_远景单人', yb, poses['pose_wide'],
         "1girl, inside an old chinese room, mud walls, wooden beams, paper window, warm lamplight"),
        ('T2_远景靠左', yb, poses['pose_wide_left'],
         "1girl, inside an old chinese room, wooden beams, paper window, snow outside, wide shot"),
        ('T3_中景', yb, poses['pose_medium'],
         "1girl, inside an old chinese room, mud walls, paper window, warm lamplight"),
        ('T4_双人远景', yb, poses['pose_two'],
         "2people, one girl one boy, inside an old chinese room, wooden beams, warm lamplight"),
    ]
    for k, (name, ref, pose, desc) in enumerate(TESTS):
        wf = build_wf(STYLE + SOLID + ", " + desc, NEG, 770001 + k, ref, pose)
        run(name, wf)

    print()
    print('输出:', OUT)
