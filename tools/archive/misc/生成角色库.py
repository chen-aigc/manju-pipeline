# -*- coding: utf-8 -*-
"""生成角色库：每个角色 6~8 张多角度定妆图

小公司的标准做法：先用统一底模 + LoRA 出一批角色设定图，
后续所有镜头都用这批图做 IP-Adapter 参考。

角度/表情清单（按剧本需要）：
    正面半身、正面全身、侧面、背面、低头的、抬头的
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

HOST = 'http://127.0.0.1:8188'
CKPT = 'Counterfeit-V2.5_fp16.safetensors'
LORA = 'hanfuSong.safetensors'
OUT = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars_lib2'

W, H, STEPS, CFG = 512, 768, 26, 7.0
LORA_W = 0.80

BASE = ("masterpiece, best quality, anime style, ancient chinese, "
        "solid colors, opaque painting, clear lineart, detailed face, "
        "(ancient chinese hanfu:1.35), (floor-length robe:1.25), "
        "(traditional chinese clothing:1.3), (long sleeves:1.2), "
        "(cloth sash:1.2), no modern clothing")

NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, japanese kimono, "
       "multiple people, crowd, deformed face, bad eyes, blurry, "
       "translucent, faded, washed out, "
       "(pants:1.3), (trousers:1.3), (jeans:1.3), (sneakers:1.4), (shoes:1.2), "
       "(suit jacket:1.3), (coat:1.2), (t-shirt:1.3), "
       "(modern dress:1.3), (modern clothes:1.3), (western clothing:1.3), "
       "(bed:1.3), (chair:1.2), (table:1.1)")

# 角色基础描述
CHARS = {
    "月白": "1girl, solo, brown hair, low ponytail, cloth string hair tie, "
            "gentle brown eyes, soft round face, beige hanfu, cross-collar robe, "
            "cream skirt, cloth sash",
    "林越": "1boy, solo, black hair, spiky hair, sharp eyes, masculine face, "
            "jade green hanfu, white inner collar, cloth sash",
}

# 姿态/角度清单：(编号, 描述, 画布比例)
SHOTS = [
    ("01_front_half", "standing, facing viewer, upper body, medium shot, "
                      "neutral calm expression, plain warm beige wall, soft even light", (512, 768)),
    ("02_front_full", "standing, facing viewer, full body, head to toe, "
                      "feet visible, plain warm beige wall, soft even light", (512, 768)),
    ("03_side", "side profile, looking away, upper body, medium shot, "
                "plain warm beige wall, soft even light", (512, 768)),
    ("04_back", "from behind, back view, hair visible, upper body, "
                "plain warm beige wall", (512, 768)),
    ("05_look_down", "head slightly down, lowered eyes, upper body, "
                     "medium close-up, plain warm beige wall", (512, 768)),
    ("06_smile", "slight smile, gentle expression, upper body, "
                 "facing viewer, plain warm beige wall", (512, 768)),
    ("07_closeup", "close-up portrait, face fills frame, detailed eyes, "
                   "plain warm beige wall, soft even light", (512, 768)),
    ("08_wide_room", "standing in an old chinese room, wooden beams, "
                     "paper window, warm lamplight, full body, wide shot", (512, 768)),
]


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def build(pos, neg, seed, w, h):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "20": {"class_type": "LoraLoader",
               "inputs": {"lora_name": LORA, "strength_model": LORA_W,
                          "strength_clip": LORA_W,
                          "model": ["4", 0], "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["20", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["20", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["20", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "lib", "images": ["8", 0]}},
    }


def run(name, wf, outdir):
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
                                          str(m[1].get('exception_message'))[:150])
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
    os.makedirs(OUT, exist_ok=True)
    print('=' * 74)
    print('生成角色库（每角色 8 张多角度）')
    print('=' * 74)

    ok, fail = 0, []
    for cname, cdesc in CHARS.items():
        cdir = os.path.join(OUT, cname)
        os.makedirs(cdir, exist_ok=True)
        print()
        print('【%s】' % cname)
        for k, (tag, desc, (w, h)) in enumerate(SHOTS):
            pos = "%s, %s, %s" % (BASE, cdesc, desc)
            seed = 20261601 + k * 137  # 每个角色固定 seed 序列，保证脸一致
            wf = build(pos, NEG, seed, w, h)
            p, info = run(tag, wf, cdir)
            if p:
                print('  %-14s %.0fs' % (tag, info))
                ok += 1
            else:
                print('  %-14s 失败: %s' % (tag, str(info)[:90]))
                fail.append('%s/%s' % (cname, tag))

    print()
    print('=' * 74)
    print('完成 %d 张，失败 %d 张' % (ok, len(fail)))
    if fail:
        print('失败:', fail)
    print('输出:', OUT)
