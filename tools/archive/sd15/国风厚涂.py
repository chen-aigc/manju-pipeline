# -*- coding: utf-8 -*-
"""国风厚涂 + 工笔 + 2.5D（可能是今天最有希望的方向）

核心思路：
    厚涂  → 不透明、有笔触厚度、不扁平
    工笔  → 精细勾勒、细节丰富
    2.5D  → 有立体感，但不是写实
    国风  → 中式审美

同时提供 4 个变体：
    A. 厚涂 + 工笔（偏绘画）
    B. 2.5D + 厚涂（偏 CG）
    C. 纯厚涂（最重的笔触）
    D. 工笔淡彩（最精细的线）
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
from V3对比 import post, get, upload_file, W, H

HOST = P.HOST
OUT = os.path.join(HERE, '_国风厚涂')
WORK = os.path.join(HERE, '_V3骨架')
LIB = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars_v3')
os.makedirs(OUT, exist_ok=True)

CKPT = "Counterfeit-V3.0_fix_fp16.safetensors"

# ===== 风格定义 =====
STYLES = {
    "A_厚涂工笔": (
        "(chinese guofeng:1.3), (thick impasto painting:1.35), "
        "(gongbi style:1.25), refined fine details, "
        "rich textures, visible brushstrokes, "
        "traditional chinese color palette, "
        "volumetric lighting, atmospheric depth",
        "(watercolor:1.4), (translucent:1.4), (flat colors:1.2), "
        "(cel shading:1.2), (sketch:1.3), (simple background:1.2)"),

    "B_2.5D厚涂": (
        "(2.5d:1.35), (chinese guofeng:1.3), (thick painting:1.3), "
        "(game cg:1.2), volumetric lighting, "
        "soft rim light, subsurface scattering, rich textures, "
        "traditional chinese color palette, detailed rendering",
        "(watercolor:1.4), (translucent:1.4), (flat:1.3), "
        "(sketch:1.3), (lineart only:1.2), (2d flat:1.2)"),

    "C_重厚涂": (
        "(thick impasto oil painting:1.4), (heavy brushstrokes:1.3), "
        "chinese guofeng, rich deep colors, "
        "dramatic chinese painting, oil on canvas texture, "
        "volumetric light, deep shadow",
        "(watercolor:1.5), (translucent:1.5), (flat:1.3), "
        "(lineart:1.3), (anime:1.15), (cartoon:1.2)"),

    "D_工笔淡彩": (
        "(chinese gongbi painting:1.4), (fine detailed linework:1.3), "
        "(delicate color wash:1.2), meticulous brushwork, "
        "traditional chinese silk painting, soft gradient, "
        "refined details, elegant composition",
        "(thick impasto:1.3), (rough brush:1.3), (flat colors:1.2), "
        "(sketch:1.3), (3d:1.2)"),
}

# 场景 + 角色
SCENE = ("ancient chinese courtyard, gray tiled roof, mud brick wall, "
         "wooden lattice window, stone steps, quiet rural house")

LY = ("(1boy:1.3), (male:1.3), solo, young man, "
      "(black hair:1.4), short spiky black hair, sharp eyes, masculine jawline, "
      "(jade green hanfu:1.3), cross-collar robe, white inner collar, "
      "(empty hands:1.4), long sleeves")

# 强负面
COMMON_NEG = ("EasyNegative, lowres, bad anatomy, bad hands, extra fingers, "
              "worst quality, watermark, text, signature, "
              "(3d render:1.3), (photo:1.4), "
              # 日系
              "(torii:1.6), (japanese architecture:1.5), (kimono:1.4), tatami, "
              # 角色
              "(green hair:1.5), (feminine:1.4), (girl:1.3), "
              # 道具
              "(weapon:1.5), (sword:1.5), (staff:1.5), (pole:1.4), "
              "(holding object:1.4), "
              # 现代
              "(pants:1.4), (sneakers:1.5), (modern clothes:1.4), "
              # 其他
              "(2people:1.5), (overly dark:1.2), (horror:1.2)")


def build(pos, neg, seed, pose_name, ref_name, lora_w=0.40, ipa_w=0.55):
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

    wf["30"] = {"class_type": "LoadImage",
                "inputs": {"image": pose_name, "upload": "image"}}
    wf["31"] = {"class_type": "ControlNetLoader",
                "inputs": {"control_net_name": P.CN_MODEL}}
    wf["32"] = {"class_type": "ControlNetApplyAdvanced",
                "inputs": {"strength": 0.95, "start_percent": 0.0, "end_percent": 0.80,
                           "positive": ["6", 0], "negative": ["7", 0],
                           "control_net": ["31", 0], "image": ["30", 0]}}

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": 32, "cfg": 7.5,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["32", 0], "negative": ["32", 1],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "gf", "images": ["8", 0]}}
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
    print('国风厚涂 + 工笔 + 2.5D')
    print('=' * 76)

    wide_up = upload_file(os.path.join(WORK, 'wide.png'), 'w.png')['name']
    med_up = upload_file(os.path.join(WORK, 'medium.png'), 'm.png')['name']
    ref = upload_file(os.path.join(LIB, '林越', '01_front.png'), 'lyf.png')['name']
    print('素材已上传\n')

    for k, (sname, (style_pos, style_neg)) in enumerate(STYLES.items()):
        pos = ("%s, %s, %s, standing outside an ancient chinese courtyard at night, "
               "heavy snow falling, stone steps, gray tiled roof, one dim lantern, "
               "cold moonlight, full body, wide shot"
               % (style_pos, SCENE, LY))
        neg = "%s, %s" % (COMMON_NEG, style_neg)
        wf = build(pos, neg, 20263001 + k, wide_up, ref)
        p, info = run2(sname, wf)
        print('  %-12s %s' % (sname, ('%.0fs' % info) if p else 'FAIL ' + str(info)[:70]))

    print()
    print('输出:', OUT)
