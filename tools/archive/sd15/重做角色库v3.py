# -*- coding: utf-8 -*-
"""重做角色库（链式继承，从纯提示词起步）

关键修正：
    ① 第一张不用任何参考图（避免继承错误造型）
    ② 提示词写死正确的服装：jade green hanfu + 白色交领 + 布腰带
    ③ 负面词压制：黑色外套、白裙、绿发、女性化
    ④ LoRA 权重降到 0.45（0.8 时画面发糊有重影）
    ⑤ 之后每张都前一张当参考，链式继承同一张脸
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
OUT = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
WORK = os.path.join(HERE, '_chars_v3_骨架')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768
LORA_W = 0.45          # 降低：0.8 时会糊
STEPS, CFG = 28, 7.5

STYLE = ("masterpiece, best quality, anime style, clean lineart, "
         "solid colors, opaque painting, vivid colors")

# 角色正确定义
CHARS = {
    "林越": {
        "base": ("(1boy:1.3), (male:1.3), solo, young man, "
                 "(black hair:1.5), short spiky black hair, "
                 "sharp eyes, masculine jawline, handsome, "
                 "(jade green hanfu:1.4), (cross-collar robe:1.3), "
                 "white inner collar, dark green cloth sash, long sleeves"),
        "neg": ("(green hair:1.5), (feminine:1.4), (girl:1.3), "
                "(black coat:1.4), (white dress:1.3), (long hair:1.2), "
                "(woman:1.3), makeup, lipstick"),
    },
    "月白": {
        "base": ("(1girl:1.3), solo, young woman, "
                 "(brown hair:1.4), low ponytail, cloth string hair tie, "
                 "gentle brown eyes, soft round face, "
                 "(beige hanfu:1.4), (cross-collar robe:1.3), "
                 "cream skirt, cloth sash, long sleeves"),
        "neg": ("(black hair:1.3), (green hair:1.4), "
                "(black coat:1.3), (modern clothes:1.4), "
                "(pants:1.3), (jeans:1.3), (sneakers:1.4)"),
    },
}

COMMON_NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
              "watermark, text, signature, logo, photo, photorealistic, 3d render, "
              "japanese kimono, translucent, washed out, faded, "
              "soft focus, blurry, gray, dull")

# 姿态序列（链式继承）
POSES = [
    ("01_front", "standing, facing viewer, upper body, medium shot, "
                 "neutral calm expression, plain warm beige wall, soft even light"),
    ("02_side",  "standing, side profile, upper body, medium shot, "
                 "looking away, plain warm beige wall"),
    ("03_closeup", "close-up portrait, face fills frame, detailed eyes, "
                   "plain warm beige wall, soft light"),
    ("04_room",  "standing in an old chinese room, wooden beams, paper window, "
                 "warm lamplight, medium shot, upper body"),
    ("05_look_down", "standing, head slightly down, lowered eyes, upper body, "
                     "medium close-up, plain warm beige wall"),
    ("06_full",  "standing, full body, head to toe, feet visible, "
                 "plain warm beige wall, soft light"),
]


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


def build(pos, neg, seed, ref_name=None, ipa_w=0.65, lora_w=LORA_W):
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
                               "start_at": 0.0, "end_at": 0.75,
                               "embeds_scaling": "V only",
                               "model": model_ref, "ipadapter": ["10", 0],
                               "image": ["12", 0], "clip_vision": ["11", 0]}}
        model_ref = ["13", 0]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "cv3", "images": ["8", 0]}}
    return wf


def run(name, wf, outdir):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败: ' + str(r)[:160]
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
                                          str(m[1].get('exception_message'))[:130])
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


if __name__ == '__main__':
    print('=' * 74)
    print('重做角色库 v3（链式继承）')
    print('  LoRA 权重 %.2f' % LORA_W)
    print('=' * 74)

    for cname, cfg in CHARS.items():
        cdir = os.path.join(OUT, cname)
        os.makedirs(cdir, exist_ok=True)
        print()
        print('【%s】' % cname)

        neg_full = COMMON_NEG + ", " + cfg["neg"]
        prev_ref = None       # 第一张不用参考图

        for k, (tag, pose_desc) in enumerate(POSES):
            pos = "%s, %s, %s" % (STYLE, cfg["base"], pose_desc)
            seed = 20262301 + k * 11     # 同一角色固定 seed 序列
            wf = build(pos, neg_full, seed, ref_name=prev_ref,
                       ipa_w=0.62 if prev_ref else 0.0)
            p, info = run(tag, wf, cdir)
            if p:
                print('  %-12s %.0fs  (参考: %s)' % (tag, info, prev_ref or '无'))
                # 下一张用这张当参考
                prev_ref = upload_file(p, '%s_%s.png' % (cname, tag))['name']
            else:
                print('  %-12s FAIL %s' % (tag, str(info)[:80]))

    print()
    print('输出:', OUT)
