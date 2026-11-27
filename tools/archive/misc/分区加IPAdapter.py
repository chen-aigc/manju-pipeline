# -*- coding: utf-8 -*-
"""分区构图 + IP-Adapter linear 组合

分区管位置，IP-Adapter 管长相。
关键调参：
    · 背景层 strength 调高（0.55 → 0.75），避免画风被压扁
    · 分区 strength 保持 1.0
    · IP-Adapter 权重给足 0.70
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
OUT = r'D:\deepseek文件区\manju\_权重扫描'
CHARS = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
CROPS = r'D:\deepseek文件区\manju\_裁脸参考图'
os.makedirs(OUT, exist_ok=True)

W, H, STEPS, CFG = 832, 1216, 26, 6.5

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, detailed faces, detailed eyes"
SOLID = "solid colors, opaque painting, clear lineart"

SCENE = ("old chinese room, mud walls, wooden beams, paper window, "
         "low wooden table, warm lamplight, interior, detailed background")

NEG = ("lowres, bad anatomy, bad hands, extra fingers, decomposed, faceless, "
       "blank face, no eyes, flat colors only, vector art, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, "
       "extra person, three people, crowd, multiple views")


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


def build_wf(ref_name, pos_person, neg, seed,
             region=(0.20, 0.0, 0.60, 1.0),
             bg_strength=0.75, ipa_weight=0.70, ipa_end=0.85):
    """分区 + IP-Adapter"""
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": neg, "clip": ["4", 1]}},
    }

    # 背景层（满幅，strength 提到 0.75，避免画风被压扁）
    wf["tB"] = {"class_type": "CLIPTextEncode",
                "inputs": {"text": "%s, %s, %s, no people" % (STYLE, SOLID, SCENE),
                           "clip": ["4", 1]}}
    wf["aB"] = {"class_type": "ConditioningSetAreaPercentage",
                "inputs": {"conditioning": ["tB", 0], "width": 1.0, "height": 1.0,
                           "x": 0.0, "y": 0.0, "strength": bg_strength}}

    # 人物层（指定区域）
    wf["tP"] = {"class_type": "CLIPTextEncode",
                "inputs": {"text": "%s, %s" % (STYLE, pos_person), "clip": ["4", 1]}}
    wf["aP"] = {"class_type": "ConditioningSetAreaPercentage",
                "inputs": {"conditioning": ["tP", 0],
                           "width": region[2], "height": region[3],
                           "x": region[0], "y": region[1], "strength": 1.0}}

    wf["m1"] = {"class_type": "ConditioningCombine",
                "inputs": {"conditioning_1": ["aB", 0], "conditioning_2": ["aP", 0]}}

    # IP-Adapter
    wf["10"] = {"class_type": "IPAdapterModelLoader",
                "inputs": {"ipadapter_file": "ip-adapter-plus_sdxl_vit-h.safetensors"}}
    wf["11"] = {"class_type": "CLIPVisionLoader",
                "inputs": {"clip_name": "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors"}}
    wf["12"] = {"class_type": "LoadImage",
                "inputs": {"image": ref_name, "upload": "image"}}
    wf["13"] = {"class_type": "IPAdapterAdvanced",
                "inputs": {"weight": ipa_weight, "weight_type": "linear",
                           "combine_embeds": "concat",
                           "start_at": 0.0, "end_at": ipa_end,
                           "embeds_scaling": "V only",
                           "model": ["4", 0], "ipadapter": ["10", 0],
                           "image": ["12", 0], "clip_vision": ["11", 0]}}

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": ["13", 0],
                          "positive": ["m1", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "rg", "images": ["8", 0]}}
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
            print('  %-18s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    # 上传裁脸参考图（构图泄漏最小）
    refs = {}
    for f in os.listdir(CROPS):
        if f.startswith('head_') and f.endswith('.png'):
            refs[f] = upload(os.path.join(CROPS, f), f).get('name', f)
    if not refs:
        for f in os.listdir(CHARS):
            if f.endswith('.png') and not f.startswith('_'):
                refs[f] = upload(os.path.join(CHARS, f), f).get('name', f)
    print('参考图:', list(refs.keys()))
    print()

    yb = refs.get('head_月白_2.png') or refs.get('月白_2.png')
    ly = refs.get('head_林越_2.png') or refs.get('林越_2.png')

    YB_P = ("1girl, solo, brown hair, low ponytail, beige hanfu, "
            "standing, full body, head to toe, facing viewer")
    LY_P = ("1boy, solo, black spiky hair, jade green hanfu, "
            "standing, full body, head to toe, facing viewer")

    print('=' * 72)
    print('分区 + IP-Adapter linear 组合测试')
    print('=' * 72)

    TESTS = [
        ('W1_ipa045', yb, YB_P, (0.18, 0.0, 0.64, 1.0), 0.90, 0.45),
        ('W2_ipa055', yb, YB_P, (0.18, 0.0, 0.64, 1.0), 0.90, 0.55),
        ('W3_ipa065', yb, YB_P, (0.18, 0.0, 0.64, 1.0), 0.90, 0.65),
        ('W4_林越055', ly, LY_P, (0.18, 0.0, 0.64, 1.0), 0.90, 0.55),
    ]
    for k, (name, ref, pos, region, bgs, ipa) in enumerate(TESTS):
        if not ref:
            print('  跳过', name)
            continue
        wf = build_wf(ref, pos, NEG, 800001 + k, region=region,
                      bg_strength=bgs, ipa_weight=ipa)
        run(name, wf)

    print()
    print('输出:', OUT)
