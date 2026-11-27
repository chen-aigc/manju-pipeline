# -*- coding: utf-8 -*-
"""雪夜入门：短片专用素材生成

需要的三类：
    ① 特写类（手、油灯、台阶、血）—— 之前管线没有
    ② 场景变体（同一场景不同构图）
    ③ 现有镜头的补充

特写不加 ControlNet 骨架（因为特写不需要人形），
改用纯提示词 + 无 IP-Adapter，靠 LoRA 保持画风。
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
OUT = os.path.join(HERE, '_雪夜入门_素材')
os.makedirs(OUT, exist_ok=True)

W, H = 512, 768

NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese kimono, (modern:1.3), (pants:1.2), (sneakers:1.3), "
       "blurry, out of focus, deformed")

STYLE = "masterpiece, best quality, anime style, ancient chinese, hanfu era"

# ===== 特写类素材（不需要骨架）=====
CLOSEUPS = [
    # (文件名, 提示词, 说明)
    ("C01_滴血的手",
     "close-up of a man's hand, blood dripping from fingers onto snow, "
     "dried bloodstains on the back of the hand, frozen red fingers, "
     "cold blue night light, shallow depth of field, detailed skin"),
    ("C02_握剑的手",
     "close-up of a man's hand gripping a sword hilt tightly, "
     "knuckles white, dried blood on the grip, ancient chinese sword, "
     "dim warm light, detailed fingers"),
    ("C03_油灯特写",
     "close-up of an oil lamp on a low wooden table, "
     "warm orange flame flickering, glass chimney slightly smoked, "
     "dark background, soft glow, shallow depth of field"),
    ("C04_台阶积雪",
     "close-up of stone steps covered in fresh snow at night, "
     "one clean swept step, snowflakes falling, "
     "cold blue moonlight, deep shadow, quiet atmosphere"),
    ("C05_针线特写",
     "close-up of hands holding a needle and thread stitching a robe, "
     "warm lamplight, wooden table, thread trailing, shallow depth of field"),
    ("C06_水盆布条",
     "close-up of a wooden basin with warm water, a cloth strip resting on the rim, "
     "steam rising, oil lamp glow, ancient chinese room"),
    ("C07_火盆",
     "close-up of a bronze brazier with burning charcoal, "
     "orange embers glowing, sparks rising, night courtyard, "
     "shallow depth of field"),
    ("C08_空碗米汤",
     "close-up of an empty clay bowl on a wooden table, "
     "dried rice porridge residue at the bottom, "
     "cold morning light, dust motes, lonely atmosphere"),
]

# ===== 场景变体（无人物）=====
SCENES = [
    ("S01_雪夜院门_广",
     "ancient chinese farmhouse courtyard gate at night, "
     "snow falling heavily, stone steps swept clean, "
     "one dim lantern above the gate, mud walls, silent, "
     "wide shot, 24mm lens, deep focus"),
    ("S02_雪夜院门_近",
     "ancient chinese courtyard gate, wooden door slightly ajar, "
     "warm light leaking from the crack, snow on the threshold, "
     "close view, 50mm lens, shallow depth of field"),
    ("S03_雪夜院门_俯",
     "looking down at a snow covered stone step, a swept path, "
     "footprints leading to a wooden gate, night, lantern light, "
     "top view, 35mm lens"),
    ("S04_屋内灯下_广",
     "inside a small ancient chinese house at night, "
     "one oil lamp on a low wooden table, mud walls, "
     "simple furniture, warm dim light, quiet, 24mm lens"),
    ("S05_屋内灯下_逆光",
     "inside an ancient chinese room, backlit by a single oil lamp, "
     "two silhouettes on the wall, wooden beams, "
     "warm orange glow, dramatic backlight, 50mm lens"),
    ("S06_门外林越",
     "a young man in blood stained jade green hanfu standing outside "
     "a wooden courtyard gate at night, snow on his shoulders, "
     "holding himself still, head lowered, not entering, "
     "full body, 24mm lens, cold blue night"),
    ("S07_灯下月白",
     "a young woman with brown ponytail in beige hanfu sitting under "
     "an oil lamp, holding a cloth, looking up, "
     "warm lamplight on her face, ancient chinese room, "
     "medium shot, 50mm lens"),
    ("S08_两人灯下",
     "a young woman tending a wounded young man's hand under an oil lamp, "
     "both in ancient chinese hanfu, warm intimate light, "
     "small room, wooden table, medium shot, 50mm lens"),
]


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def build_simple(pos, neg, seed, w=W, h=H, lora_w=0.80):
    """无 ControlNet、无 IP-Adapter 的纯提示词出图（适合特写/场景）"""
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": P.CKPT}},
        "20": {"class_type": "LoraLoader",
               "inputs": {"lora_name": P.LORA, "strength_model": lora_w,
                          "strength_clip": lora_w,
                          "model": ["4", 0], "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["20", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["20", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": 26, "cfg": 7.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["20", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "mv", "images": ["8", 0]}},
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
    print('雪夜入门 · 素材生成')
    print('=' * 74)

    # 特写类
    print('\n【特写类】')
    for k, (name, desc) in enumerate(CLOSEUPS):
        pos = "%s, %s" % (STYLE, desc)
        wf = build_simple(pos, NEG, 20261901 + k * 37)
        p, info = run(name, wf, OUT)
        print('  %-16s %s' % (name, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:70]))

    # 场景类
    print('\n【场景类】')
    for k, (name, desc) in enumerate(SCENES):
        pos = "%s, %s" % (STYLE, desc)
        wf = build_simple(pos, NEG, 20262001 + k * 41)
        p, info = run(name, wf, OUT)
        print('  %-16s %s' % (name, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:70]))

    print()
    print('输出:', OUT)
