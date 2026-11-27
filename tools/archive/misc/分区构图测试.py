# -*- coding: utf-8 -*-
"""分区构图（Regional Prompt）：把画面切成固定区域，每块单独写提示词

原理：
    CLIPTextEncode(左区描述) → ConditioningSetAreaPercentage(x=0,   w=0.42)
    CLIPTextEncode(右区描述) → ConditioningSetAreaPercentage(x=0.58, w=0.42)
    CLIPTextEncode(背景描述) → ConditioningSetAreaPercentage(x=0,   w=1.0)
    → ConditioningCombine 合并 → KSampler

这样每个人物被"钉死"在指定区域，构图完全可控。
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
OUT = r'D:\deepseek文件区\manju\_分区构图测试'
CHARS = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
os.makedirs(OUT, exist_ok=True)

W, H, STEPS, CFG = 832, 1216, 26, 6.5

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style"
SOLID = "solid colors, opaque painting, clear lineart"

# 场景词（背景层）
SCENE_WORDS = ("old chinese room, mud walls, wooden beams, paper window, "
               "low wooden table, warm lamplight, interior")

NEG = ("lowres, bad anatomy, bad hands, extra fingers, decomposed, "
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


def build_region(wf, cid, text, x, y, w, h, strength=1.0):
    """往工作流里加一组「文本 → 区域」节点，返回 conditioning 引用"""
    text_node = "t%s" % cid
    area_node = "a%s" % cid
    wf[text_node] = {"class_type": "CLIPTextEncode",
                     "inputs": {"text": text, "clip": ["4", 1]}}
    wf[area_node] = {"class_type": "ConditioningSetAreaPercentage",
                     "inputs": {"conditioning": [text_node, 0],
                                "width": w, "height": h,
                                "x": x, "y": y, "strength": strength}}
    return [area_node, 0]


def merge_conds(wf, conds, tag="m"):
    """用 ConditioningCombine 把多个区域条件合并"""
    if len(conds) == 1:
        return conds[0]
    cur = conds[0]
    for k, c in enumerate(conds[1:], 1):
        nid = "%s%d" % (tag, k)
        wf[nid] = {"class_type": "ConditioningCombine",
                   "inputs": {"conditioning_1": cur, "conditioning_2": c}}
        cur = [nid, 0]
    return cur


def build_two_people(pos_left, pos_right, neg, seed, scale=0.30):
    """双人分区：左 40% 一个人，右 40% 一个人，背景铺满"""
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
    }
    left = build_region(wf, "L", pos_left, 0.0, 0.0, 0.45, 1.0)
    right = build_region(wf, "R", pos_right, 0.55, 0.0, 0.45, 1.0)
    bg = build_region(wf, "B", "%s, %s, %s, no people" % (STYLE, SOLID, SCENE_WORDS),
                      0.0, 0.0, 1.0, 1.0, strength=0.55)
    merged = merge_conds(wf, [bg, left, right])

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": ["4", 0],
                          "positive": merged, "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "region", "images": ["8", 0]}}
    return wf


def build_one_person(pos_person, neg, seed, region=(0.15, 0.0, 0.70, 1.0),
                     bg_strength=0.55):
    """单人分区：人物占中间区域，背景铺满"""
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["4", 1]}},
    }
    bg = build_region(wf, "B", "%s, %s, %s, no people" % (STYLE, SOLID, SCENE_WORDS),
                      0.0, 0.0, 1.0, 1.0, strength=bg_strength)
    p = build_region(wf, "P", pos_person, *region)
    merged = merge_conds(wf, [bg, p])

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": ["4", 0],
                          "positive": merged, "negative": ["7", 0],
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "region1", "images": ["8", 0]}}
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
            print('  %-14s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    print('=' * 72)
    print('分区构图测试（ConditioningSetAreaPercentage）')
    print('=' * 72)

    YB = ("%s, %s, 1girl, solo, brown hair, low ponytail, beige hanfu, "
          "standing, full body, facing viewer" % (STYLE, SOLID))
    LY = ("%s, %s, 1boy, solo, black spiky hair, jade green hanfu, "
          "standing, full body, facing viewer" % (STYLE, SOLID))

    # 单人：人物占中间偏左区域
    run('R1_单人居中', build_one_person(YB, NEG, 790001, region=(0.22, 0.02, 0.56, 0.96)))
    run('R2_单人靠左', build_one_person(YB, NEG, 790002, region=(0.03, 0.02, 0.48, 0.96)))
    # 双人：左右分区
    run('R3_双人左右', build_two_people(YB, LY, NEG, 790003))

    print()
    print('输出:', OUT)
