# -*- coding: utf-8 -*-
"""短提示词版 8 镜验证

核心：提示词压到 15~20 词，其余交给骨架 + 参考图 + LoRA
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
from V3对比 import post, get, upload_file

W, H = 640, 960      # 提高分辨率，让脸有细节

HOST = P.HOST
OUT = os.path.join(HERE, '_短词修正_8镜')
WORK = os.path.join(HERE, '_短词骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
SCRIPT = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'script_优化版2.json')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# 角色极简描述（只保留识别特征）
CHAR_MIN = {
    '月白': "1girl, brown ponytail, beige cross-collar robe, cloth sash, long skirt",
    '林越': "1boy, black spiky hair, jade green cross-collar robe, dark sash",
}

# 场景极简映射（3~5 词）
SCENE_MIN = {
    '院门外':   "snowy courtyard, wooden gate, night",
    '院门内':   "chinese courtyard, wooden gate, stone ground",
    '破屋屋内': "old chinese room, wooden beams, paper window",
    '屋内灯下': "chinese room, oil lamp, wooden table",
}

# 景别词（1~2 词）
SHOT_MIN = {
    '远景':   "full body",
    '中景':   "medium shot",
    '近景':   "close-up",
    '特写':   "face close-up",
    '过肩':   "over the shoulder",
    '空镜':   "empty scene",
    '死物':   "close-up of objects",
}

NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
       "worst quality, watermark, text, signature, "
       "green hair, feminine, girl, kimono, "
       "(weapon:1.6), (sword:1.6), (staff:1.6), (umbrella:1.6), "
       "(holding:1.5), pants, sneakers, modern clothes, "
       "(bathrobe:1.4), (yukata:1.4), (one-piece robe:1.3), "
       "(flowing ribbon:1.4), (long scarf:1.3), (trailing cloth:1.3), "
       "multiple people, crowd")


def build(pos, neg, seed, pose_name=None, ref_name=None, lora_w=0.35,
          ipa_w=0.68, cn_strength=0.92):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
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
                               "start_at": 0.0, "end_at": 0.60,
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
                               "start_percent": 0.0, "end_percent": 0.80,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 30, "cfg": 7.0,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "short", "images": ["8", 0]}}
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
    print('=' * 76)
    print('短提示词版 8 镜')
    print('=' * 76)

    shots = json.load(open(SCRIPT, encoding='utf-8'))['shots']
    info = {s['index']: s for s in shots}

    # 参考图（用 chars_v3，裁脸版更能约束长相）
    from 图生图_裁脸 import crop_face
    refs = {}
    for cname in ('月白', '林越'):
        src = os.path.join(LIB, cname, '01_front.png')
        if os.path.exists(src):
            fp = os.path.join(WORK, 'face_%s.png' % cname)
            crop_face(src, fp)
            refs[cname] = upload_file(fp, 'f_%s.png' % cname)['name']
    print('参考图:', list(refs.keys()))

    # 骨架缓存
    poses = {}

    def get_pose(st):
        if st in poses:
            return poses[st]
        res = P.pose_for_shot(st, 1)
        if not res:
            return None
        pp = os.path.join(WORK, 'pose_%s.png' % st)
        P.draw_pose(res[0], W, H, pp)
        up = upload_file(pp, 'p_%s.png' % st)['name']
        poses[st] = up
        return up

    print()
    # 选 8 个代表性镜头
    PICKS = [1, 3, 6, 9, 14, 20, 34, 40]

    for idx in PICKS:
        s = info[idx]
        st = s['shot_type']
        chars = [str(c).strip() for c in (s.get('characters') or [])]
        scene = s.get('scene', '')

        # 构建极简提示词
        parts = []
        if chars and chars[0] in CHAR_MIN:
            parts.append(CHAR_MIN[chars[0]])
        elif chars:
            parts.append(CHAR_MIN['林越'])
        parts.append(SCENE_MIN.get(scene, "chinese courtyard"))
        parts.append(SHOT_MIN.get(st, "medium shot"))

        pos = ", ".join(parts)
        n_words = len(pos.replace(',', ' ').split())

        pose_up = get_pose(st) if st not in ('空镜', '死物') else None
        ref = refs.get(chars[0]) if chars and chars[0] in refs else None

        wf = build(pos, NEG, 20263501 + idx, pose_name=pose_up, ref_name=ref)
        p, r = run2('S%02d' % idx, wf)
        print('#%-2d %-6s %-4s %2d词  %s | %s' % (
            idx, st, len(chars), n_words,
            ('%.0fs' % r) if p else 'FAIL',
            pos[:60]))

    # 拼图
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 14)
    CW, CH, PAD, HEAD = 200, 300, 5, 20
    files = [(i, os.path.join(OUT, 'S%02d.png' % i)) for i in PICKS]
    sh = Image.new('RGB', (8*(CW+PAD)+PAD, CH+HEAD+PAD), (22,22,24))
    d = ImageDraw.Draw(sh)
    for k, (i, p) in enumerate(files):
        x = PAD + k*(CW+PAD)
        s = info[i]
        d.text((x+2, 1), '#%02d %s' % (i, s['shot_type']), fill=(140,220,140), font=font)
        if os.path.exists(p):
            im = Image.open(p).convert('RGB')
            rat = max(CW/im.width, CH/im.height)
            im = im.resize((int(im.width*rat), int(im.height*rat)), Image.LANCZOS)
            l = (im.width-CW)//2; t = (im.height-CH)//2
            sh.paste(im.crop((l,t,l+CW,t+CH)), (x, HEAD))
    out = os.path.join(OUT, '_总览.png')
    sh.save(out, quality=95)
    print()
    print('总览:', out)
