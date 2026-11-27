# -*- coding: utf-8 -*-
"""LoRA 权重对比：验证画风怪是不是 hanfuSong 造成的

同一提示词 + 同一骨架 + 同一参考图，
只改 LoRA 权重：0.0 / 0.4 / 0.8
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

HERE = r'D:\deepseek文件区\manju'
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(HERE, 'tools'))

import SD15完整管线 as P

HOST = P.HOST
OUT = os.path.join(HERE, '_LoRA权重点验')
WORK = os.path.join(HERE, '_LoRA骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_lib2')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768

# 用林越中景作测试
NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese kimono, (green hair:1.4), (modern clothes:1.3), "
       "translucent, washed out, faded colors, soft focus, blurry, "
       "(sitting:1.3), (seated:1.3), (pants:1.2), (sneakers:1.3)")

POS = ("masterpiece, best quality, anime style, clean lineart, solid colors, "
       "opaque painting, (black hair:1.4), (male:1.3), spiky hair, sharp eyes, "
       "masculine face, jade green hanfu, white inner collar, cloth sash, "
       "standing, medium shot, waist up, "
       "ancient chinese room, wooden beams, paper window, warm lamplight, "
       "detailed face, 50mm lens, f/4")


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


def build(pose_name, ref_name, lora_w, ipa_w=0.72):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": P.CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
    }
    clip_ref = ["4", 1]
    model_ref = ["4", 0]
    if lora_w > 0:
        wf["20"] = {"class_type": "LoraLoader",
                    "inputs": {"lora_name": P.LORA, "strength_model": lora_w,
                               "strength_clip": lora_w,
                               "model": ["4", 0], "clip": ["4", 1]}}
        clip_ref = ["20", 1]
        model_ref = ["20", 0]
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": POS, "clip": clip_ref}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": clip_ref}}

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
                               "start_at": 0.0, "end_at": 0.85,
                               "embeds_scaling": "V only",
                               "model": model_ref, "ipadapter": ["10", 0],
                               "image": ["12", 0], "clip_vision": ["11", 0]}}
        model_ref = ["13", 0]

    wf["30"] = {"class_type": "LoadImage",
                "inputs": {"image": pose_name, "upload": "image"}}
    wf["31"] = {"class_type": "ControlNetLoader",
                "inputs": {"control_net_name": P.CN_MODEL}}
    wf["32"] = {"class_type": "ControlNetApplyAdvanced",
                "inputs": {"strength": 1.0, "start_percent": 0.0, "end_percent": 0.9,
                           "positive": ["6", 0], "negative": ["7", 0],
                           "control_net": ["31", 0], "image": ["30", 0]}}
    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": 20262201, "steps": 28, "cfg": 7.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["32", 0], "negative": ["32", 1],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "lw", "images": ["8", 0]}}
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
    print('LoRA 权重对比（0 = 不用 LoRA）')
    print('=' * 74)

    # 中景骨架
    res = P.pose_for_shot('中景', 1)
    pts, prof = res
    pp = os.path.join(WORK, 'medium.png')
    P.draw_pose(pts, W, H, pp)
    pose_up = upload_file(pp, 'med.png')['name']

    ref_path = os.path.join(LIB, '林越', '01_front_half.png')
    ref = upload_file(ref_path, 'ly_ref.png')['name']
    print('骨架:', os.path.basename(pp))
    print('参考:', os.path.basename(ref_path))
    print()

    for lw in (0.0, 0.4, 0.8):
        wf = build(pose_up, ref, lw)
        p, info = run('LoRA_%.1f' % lw, wf)
        print('  LoRA %.1f  %s' % (lw, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:70]))

    print()
    print('输出:', OUT)
