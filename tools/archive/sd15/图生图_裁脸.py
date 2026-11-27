# -*- coding: utf-8 -*-
"""图生图 + 只裁脸的参考图

核心修正：
    参考图从"全身立绘"改成"只裁脸"
    → IP-Adapter 只学脸，不学姿势和道具
    → 姿势/构图交给底图 + ControlNet

组合：
    底图（场景+光影+构图）+ 全脸参考（长相）+ 骨架（姿势）→ 结果
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.stdout.reconfigure(encoding='utf-8')

from PIL import Image

HERE = r'D:\deepseek文件区\manju'
sys.path.insert(0, os.path.join(HERE, 'src'))
sys.path.insert(0, os.path.join(HERE, 'tools'))

import SD15完整管线 as P
from V3对比 import post, get, upload_file, W, H

HOST = P.HOST
OUT = os.path.join(HERE, '_图生图_裁脸')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
FACE_DIR = os.path.join(HERE, '_脸部参考')
os.makedirs(OUT, exist_ok=True)
os.makedirs(FACE_DIR, exist_ok=True)

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# 底图
BASE = os.path.join(HERE, '_雪夜入门_素材', 'S02_雪夜院门_近.png')

POS_PERSON = ("masterpiece, best quality, anime style, "
              "1boy, black spiky hair, jade green hanfu, white inner collar, "
              "standing with arms at sides")

NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "green hair, feminine, girl, kimono, "
       "(weapon:1.6), (sword:1.6), (staff:1.6), (umbrella:1.6), "
       "(pole:1.5), (holding:1.5), (handheld object:1.5), "
       "pants, sneakers, modern clothes")


def crop_face(src_path, out_path, box_ratio=(0.28, 0.05, 0.75, 0.42)):
    """从角色图里裁出头部区域（只给脸，不给姿势）"""
    im = Image.open(src_path).convert('RGB')
    w, h = im.size
    x0, y0, x1, y1 = box_ratio
    c = im.crop((int(w*x0), int(h*y0), int(w*x1), int(h*y1)))
    # 放大到 512 保证信息量
    cw, ch = c.size
    scale = 512 / max(cw, ch)
    c = c.resize((int(cw*scale), int(ch*scale)), Image.LANCZOS)
    c.save(out_path, quality=95)
    return out_path


def build(base_name, pos, neg, seed, denoise, pose_name, ref_name,
          lora_w=0.35, ipa_w=0.70, ipa_end=0.55):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "50": {"class_type": "LoadImage",
               "inputs": {"image": base_name, "upload": "image"}},
        "51": {"class_type": "VAEEncode",
               "inputs": {"pixels": ["50", 0], "vae": ["4", 2]}},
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
                               "start_at": 0.0, "end_at": ipa_end,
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
                    "inputs": {"strength": 0.90, "start_percent": 0.0, "end_percent": 0.75,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 30, "cfg": 7.0,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": denoise, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["51", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "i2if", "images": ["8", 0]}}
    return wf


def run2(name, wf):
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
    print('图生图 + 裁脸参考')
    print('=' * 74)

    # 裁脸
    src_ly = os.path.join(LIB, '林越', '01_front.png')
    face_path = os.path.join(FACE_DIR, 'ly_face.png')
    crop_face(src_ly, face_path)
    print('裁脸:', face_path, Image.open(face_path).size)

    face_up = upload_file(face_path, 'ly_face.png')['name']
    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    base_up = upload_file(BASE, 'base_s02.png')['name']
    print('底图/骨架/脸参考已上传\n')

    tests = [
        ("F1_d55_ipa70", 0.55, 0.70, 0.55),
        ("F2_d60_ipa60", 0.60, 0.60, 0.50),
        ("F3_d50_ipa80", 0.50, 0.80, 0.60),
    ]

    for name, dn, ipa, iend in tests:
        wf = build(base_up, POS_PERSON, NEG, 20263301, dn,
                   wide_up, face_up, lora_w=0.35, ipa_w=ipa, ipa_end=iend)
        p, info = run2(name, wf)
        print('  %-14s d=%.2f ipa=%.2f  %s' % (
            name, dn, ipa, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:60]))

    # 拼图
    from PIL import ImageDraw, ImageFont
    items = [('底图 S02', BASE), ('裁脸参考', face_path)]
    items += [(n, os.path.join(OUT, n+'.png')) for n in ['F1_d55_ipa70','F2_d60_ipa60','F3_d50_ipa80']]
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 15)
    CW, CH, PAD, HEAD = 270, 405, 6, 22
    sh = Image.new('RGB', (5*(CW+PAD)+PAD, CH+HEAD+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k, (lab, p) in enumerate(items):
        x = PAD + k*(CW+PAD)
        col = (255,210,90) if k < 2 else (140,220,140)
        d.text((x+3, 2), lab, fill=col, font=font)
        if os.path.exists(p):
            im = Image.open(p).convert('RGB')
            rat = max(CW/im.width, CH/im.height)
            im = im.resize((int(im.width*rat), int(im.height*rat)), Image.LANCZOS)
            l = (im.width-CW)//2; t = (im.height-CH)//2
            sh.paste(im.crop((l,t,l+CW,t+CH)), (x, HEAD))
    out = os.path.join(OUT, '_对比.png')
    sh.save(out, quality=95)
    print()
    print('对比:', out)
