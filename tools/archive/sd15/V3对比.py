# -*- coding: utf-8 -*-
"""V2.5 vs V3.0 对比：同一套提示词/骨架/参考图，只换底模

同时测试三个维度：
    ① 纯提示词 + 骨架（无参考图）→ 看场景能力
    ② 骨架 + 参考图 → 看角色锁定
    ③ 输出风格对比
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
OUT = os.path.join(HERE, '_V3对比')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768

CKPTS = [
    ("V25", "Counterfeit-V2.5_fp16.safetensors"),
    ("V30", "Counterfeit-V3.0_fix_fp16.safetensors"),
]

# V3.0 推荐用 EasyNegative
NEG_V25 = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
           "watermark, text, signature, logo, photo, photorealistic, 3d render, "
           "japanese kimono, (green hair:1.4), (feminine:1.3), "
           "(pants:1.3), (sneakers:1.4), (modern clothes:1.3), "
           "(holding object:1.3), (2people:1.4), (sitting:1.3)")

NEG_V30 = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
           "worst quality, watermark, text, signature, "
           "(3d:1.3), (photo:1.3), "
           "(green hair:1.4), (feminine:1.3), "
           "(pants:1.3), (sneakers:1.4), (modern clothes:1.3), "
           "(holding object:1.3), (2people:1.4), (sitting:1.3)")

# 场景提示词（动画截图感）
LY = ("(1boy:1.3), (male:1.3), solo, young man, "
      "(black hair:1.5), short spiky black hair, sharp eyes, masculine jawline, "
      "(jade green hanfu:1.35), cross-collar robe, white inner collar, cloth sash")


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


def build(ckpt, pos, neg, seed, pose_name=None, ref_name=None,
          lora_w=0.35, ipa_w=0.58, cn_strength=1.0, steps=28, cfg=7.5):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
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

    pos_ref, neg_ref = ["6", 0], ["7", 0]
    if pose_name:
        wf["30"] = {"class_type": "LoadImage",
                    "inputs": {"image": pose_name, "upload": "image"}}
        wf["31"] = {"class_type": "ControlNetLoader",
                    "inputs": {"control_net_name": P.CN_MODEL}}
        wf["32"] = {"class_type": "ControlNetApplyAdvanced",
                    "inputs": {"strength": cn_strength,
                               "start_percent": 0.0, "end_percent": 0.9,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": steps, "cfg": cfg,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "v3c", "images": ["8", 0]}}
    return wf


def run(name, wf):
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
            dst = os.path.join(OUT, name + '.png')
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            return dst, round(time.time() - t0, 1)
    return None, '超时'


if __name__ == '__main__':
    print('=' * 74)
    print('Counterfeit V2.5 vs V3.0')
    print('=' * 74)

    # 骨架（远景，人物不居中也测一下）
    res_w = P.pose_for_shot('远景', 1)
    pw = os.path.join(WORK, 'wide.png')
    P.draw_pose(res_w[0], W, H, pw)
    wide_up = upload_file(pw, 'wide.png')['name']

    res_m = P.pose_for_shot('中景', 1)
    pm = os.path.join(WORK, 'medium.png')
    P.draw_pose(res_m[0], W, H, pm)
    med_up = upload_file(pm, 'medium.png')['name']

    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']
    print('骨架 + 参考图已上传\n')

    SCENE_A = ("masterpiece, best quality, anime screencap, 2d animation frame, "
               "cinematic still, %s, standing outside a snow covered wooden "
               "courtyard gate at night, heavy snow falling, one dim lantern, "
               "cold blue moonlight, warm lantern glow on face, "
               "full body, wide shot, 24mm lens, detailed background" % LY)

    SCENE_B = ("masterpiece, best quality, anime screencap, 2d animation frame, "
               "cinematic still, %s, standing inside a dim ancient chinese house, "
               "one oil lamp on wooden table, warm orange light, "
               "medium shot, 50mm lens, detailed background" % LY)

    tests = [
        ("A_雪夜门外_无参考", wide_up, None, SCENE_A),
        ("B_室内灯下_无参考", med_up, None, SCENE_B),
        ("C_室内灯下_有参考", med_up, ref, SCENE_B),
    ]

    for ck_tag, ckpt in CKPTS:
        neg = NEG_V25 if ck_tag == "V25" else NEG_V30
        print('【%s】%s' % (ck_tag, ckpt[:30]))
        for k, (name, pose, refn, pos) in enumerate(tests):
            wf = build(ckpt, pos, neg, 20262701 + k, pose_name=pose, ref_name=refn)
            p, info = run('%s_%s' % (ck_tag, name), wf)
            print('  %-22s %s' % (name, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))
        print()

    print('输出:', OUT)
