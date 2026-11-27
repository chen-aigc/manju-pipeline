# -*- coding: utf-8 -*-
"""重新生成 4 张失败的素材（用骨架控制）

失败原因：纯提示词时 SD1.5 默认画完整的人。
修复思路：
    道具/空景  → 全黑骨架（无人）+ 强负面压制人物
    手部特写  → 局部骨架（只有手臂两段）
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image, ImageDraw

HERE = r'D:\deepseek文件区\manju'
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(HERE, 'tools'))

import SD15完整管线 as P

HOST = P.HOST
OUT = os.path.join(HERE, '_重生成素材')
WORK = os.path.join(HERE, '_重生成骨架')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768

# 强负面：压制人物出现
NEG_NOPEOPLE = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
                "watermark, text, signature, logo, photo, photorealistic, 3d render, "
                "japanese kimono, (modern:1.3), "
                "(person:1.9), (human:1.9), (1girl:1.9), (1boy:1.9), "
                "(girl:1.8), (woman:1.8), (man:1.8), (face:1.7), (figure:1.6), "
                "people, crowd, portrait, silhouette, body, skin, hair, clothes, "
                "robe, hanfu, hands")

# 手部特写用：允许手，禁止整人
NEG_HAND = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
            "watermark, text, signature, logo, photo, photorealistic, 3d render, "
            "(face:1.7), (head:1.6), (person:1.5), (body:1.4), "
            "people, crowd, portrait, full body, deformed fingers")

STYLE = "masterpiece, best quality, anime style, ancient chinese, hanfu era"


def make_black(w=W, h=H):
    """全黑骨架 = 不约束人物"""
    return Image.new('RGB', (w, h), (0, 0, 0))


def make_arm_skeleton(w=W, h=H, side='right', top=0.15, bottom=0.85):
    """只画一条手臂（手腕->肘->肩），模拟手部特写

    side: 'right' 手臂在画面左半（因为 OpenPose 的右臂颜色在左）
    """
    im = Image.new('RGB', (w, h), (0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = 0.50 if side == 'right' else 0.50
    # 肩、肘、腕 三点（竖向排列，像俯拍手臂）
    sh  = (int(w*0.52), int(h*top))
    elb = (int(w*0.48), int(h*((top+bottom)/2)))
    wr  = (int(w*0.44), int(h*bottom))
    # OpenPose: 2=右肩 3=右肘 4=右腕  (255,170,0)/(255,255,0)/(170,255,0)
    d.line([sh, elb], fill=(255,255,0), width=14)
    d.line([elb, wr], fill=(170,255,0), width=14)
    for pt, col in ((sh,(255,170,0)), (elb,(255,255,0)), (wr,(170,255,0))):
        d.ellipse([pt[0]-9, pt[1]-9, pt[0]+9, pt[1]+9], fill=col)
    return im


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


def build(pose_name, pos, neg, seed, cn_strength=1.0):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": P.CKPT}},
        "20": {"class_type": "LoraLoader",
               "inputs": {"lora_name": P.LORA, "strength_model": 0.80,
                          "strength_clip": 0.80,
                          "model": ["4", 0], "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["20", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["20", 1]}},
        "30": {"class_type": "LoadImage", "inputs": {"image": pose_name, "upload": "image"}},
        "31": {"class_type": "ControlNetLoader",
               "inputs": {"control_net_name": P.CN_MODEL}},
        "32": {"class_type": "ControlNetApplyAdvanced",
               "inputs": {"strength": cn_strength,
                          "start_percent": 0.0, "end_percent": 1.0,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "control_net": ["31", 0], "image": ["30", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": 26, "cfg": 7.5,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["20", 0],
                         "positive": ["32", 0], "negative": ["32", 1],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "reg", "images": ["8", 0]}},
    }


def run(name, wf):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败: ' + str(r)[:200]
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
    print('重新生成失败的 4 张素材')
    print('=' * 74)

    # 全黑骨架（无人物）
    black = os.path.join(WORK, 'black.png')
    make_black().save(black)
    black_up = upload_file(black, 'black.png')['name']
    print('全黑骨架已上传')

    # 手臂骨架（手部特写）
    arm = os.path.join(WORK, 'arm.png')
    make_arm_skeleton().save(arm)
    arm_up = upload_file(arm, 'arm.png')['name']
    print('手臂骨架已上传')

    tasks = [
        # (名称, 骨架, 提示词, 负面词, 强度)
        ("R1_提灯的手", arm_up,
         STYLE + ", close-up of a hand holding an oil lantern by its handle, "
                 "fingers wrapped around the metal ring, warm lantern glow, "
                 "dark background, detailed hand, shallow depth of field, 85mm lens",
         NEG_HAND, 1.0),

        ("R2_灯笼特写", black_up,
         STYLE + ", close-up of a vintage oil lantern on the ground, "
                 "warm orange flame inside glass chimney, metal frame, "
                 "snow at its base, dark night background, warm glow, "
                 "shallow depth of field, 85mm lens",
         NEG_NOPEOPLE, 1.0),

        ("R3_灯下桌面", black_up,
         STYLE + ", close-up of a low wooden table in a dim ancient house, "
                 "an oil lamp with warm flame at the corner, "
                 "a white cloth and a clay bowl on the table, "
                 "wood grain visible, warm dim light, 50mm lens",
         NEG_NOPEOPLE, 1.0),

        ("R4_屋内一角", black_up,
         STYLE + ", corner of a small ancient chinese room, "
                 "wooden wall, a paper window on the right with soft moonlight, "
                 "a low stool and a bamboo basket, quiet and empty, "
                 "dim warm light, 35mm lens",
         NEG_NOPEOPLE, 1.0),
    ]

    for k, (name, pose, pos, neg, strength) in enumerate(tasks):
        wf = build(pose, pos, neg, 20262101 + k * 53, cn_strength=strength)
        p, info = run(name, wf)
        print('  %-14s %s' % (name, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:80]))

    print()
    print('输出:', OUT)
