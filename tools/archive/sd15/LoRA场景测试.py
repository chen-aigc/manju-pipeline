# -*- coding: utf-8 -*-
"""决定性测试：LoRA 权重 0 / 0.2 / 0.5 对"场景感"的影响

同一个提示词（雪夜门外），只改 LoRA 权重。
如果关掉 LoRA 后场景/光影恢复 → 确认 hanfuSong 是罪魁祸首。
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
from 完整场景测试 import (post, get, upload_file, build as _build_unused,
                          SCREENCAP, LY, NEG, W, H)

HOST = P.HOST
OUT = os.path.join(HERE, '_LoRA场景测试')
WORK = os.path.join(HERE, '_完整场景骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)

POS = ("%s, %s, standing outside a snow covered wooden courtyard gate at night, "
       "heavy snow falling, one dim lantern above the gate, cold blue moonlight, "
       "warm lantern glow on his face, head slightly lowered, not entering, "
       "full body, wide shot, 24mm lens" % (SCREENCAP, LY))


def build(pos, neg, seed, pose_name, ref_name, lora_w, ipa_w=0.55):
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
                               "start_at": 0.0, "end_at": 0.70,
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
               "inputs": {"seed": 20262601, "steps": 28, "cfg": 7.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["32", 0], "negative": ["32", 1],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "lz", "images": ["8", 0]}}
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
    print('LoRA 权重对场景感的影响')
    print('=' * 74)

    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']

    for lw in (0.0, 0.2, 0.5):
        wf = build(POS, NEG, 20262601, wide_up, ref, lw)
        p, info = run('LoRA_%.1f' % lw, wf)
        print('  LoRA %.1f  %s' % (lw, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:70]))

    print()
    print('输出:', OUT)
