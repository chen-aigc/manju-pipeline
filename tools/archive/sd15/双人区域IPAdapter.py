# -*- coding: utf-8 -*-
"""双人镜：区域 IP-Adapter 测试

思路：
    左半边蒙版 + 林越参考图 → 左边画林越
    右半边蒙版 + 月白参考图 → 右边画月白
    用 IPAdapterRegionalConditioning 的 mask 参数实现

前提：
    · ControlNet 骨架已经保证"两个人站在左/右两边"
    · 区域 IP-Adapter 负责"各自长什么样"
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

from manju.headlock.profile import get_profile
import SD15完整管线 as P

HOST = P.HOST
OUT = os.path.join(HERE, '_双人区域IPAdapter')
WORK = os.path.join(HERE, '_双人区域工作区')
CHARS = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars')
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

W, H = 512, 768

CKPT = P.CKPT
LORA = P.LORA
CN_MODEL = P.CN_MODEL
IPADAPTER = P.IPADAPTER
CLIP_VISION = P.CLIP_VISION

NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, logo, modern clothes, japanese kimono, "
       "deformed face, bad eyes, blurry")

POS = ("masterpiece, best quality, anime style, 2people, one male one female, "
       "a young man with black spiky hair in jade green hanfu on the left, "
       "a young woman with brown ponytail in beige hanfu on the right, "
       "both standing side by side, ancient chinese room, wooden beams, "
       "paper window, warm lamplight, detailed faces")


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


def make_side_mask(w, h, side='left', out_path=None, soft=18):
    """左/右半边蒙版（软边过渡）"""
    m = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(m)
    if side == 'left':
        d.rectangle([0, 0, int(w * 0.48), h], fill=255)
    else:
        d.rectangle([int(w * 0.52), 0, w, h], fill=255)
    if soft:
        from PIL import ImageFilter
        m = m.filter(ImageFilter.GaussianBlur(soft))
    if out_path:
        Image.merge('RGB', (m, m, m)).save(out_path)
    return m


def build_wf(pose_name, ref_left, ref_right, left_mask_name, right_mask_name,
             left_ref_name, right_ref_name, seed,
             ipa_w=0.85, cn_strength=1.0, cn_end=0.9):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "20": {"class_type": "LoraLoader",
               "inputs": {"lora_name": LORA, "strength_model": 0.8,
                          "strength_clip": 0.8,
                          "model": ["4", 0], "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": POS, "clip": ["20", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["20", 1]}},
        # ControlNet：锁两人位置
        "30": {"class_type": "LoadImage",
               "inputs": {"image": pose_name, "upload": "image"}},
        "31": {"class_type": "ControlNetLoader",
               "inputs": {"control_net_name": CN_MODEL}},
        "32": {"class_type": "ControlNetApplyAdvanced",
               "inputs": {"strength": cn_strength,
                          "start_percent": 0.0, "end_percent": cn_end,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "control_net": ["31", 0], "image": ["30", 0]}},
        # IP-Adapter 模型 + CLIP Vision（共用）
        "40": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": IPADAPTER}},
        "41": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": CLIP_VISION}},
        # 左：林越
        "42": {"class_type": "LoadImage",
               "inputs": {"image": left_ref_name, "upload": "image"}},
        "43": {"class_type": "LoadImage",
               "inputs": {"image": left_mask_name, "upload": "image"}},
        "44": {"class_type": "ImageToMask",
               "inputs": {"image": ["43", 0], "channel": "red"}},
        "45": {"class_type": "IPAdapterRegionalConditioning",
               "inputs": {"image": ["42", 0], "image_weight": ipa_w,
                          "prompt_weight": 1.0, "weight_type": "linear",
                          "start_at": 0.0, "end_at": 0.85,
                          "mask": ["44", 0],
                          "positive": ["32", 0], "negative": ["32", 1]}},
        # 右：月白
        "46": {"class_type": "LoadImage",
               "inputs": {"image": right_ref_name, "upload": "image"}},
        "47": {"class_type": "LoadImage",
               "inputs": {"image": right_mask_name, "upload": "image"}},
        "48": {"class_type": "ImageToMask",
               "inputs": {"image": ["47", 0], "channel": "red"}},
        "49": {"class_type": "IPAdapterRegionalConditioning",
               "inputs": {"image": ["46", 0], "image_weight": ipa_w,
                          "prompt_weight": 1.0, "weight_type": "linear",
                          "start_at": 0.0, "end_at": 0.85,
                          "mask": ["48", 0],
                          "positive": ["45", 1], "negative": ["45", 2]}},
        # 合并两次区域条件
        "50": {"class_type": "IPAdapterCombineParams",
               "inputs": {"params_1": ["45", 0], "params_2": ["49", 0]}},
        "51": {"class_type": "IPAdapterFromParams",
               "inputs": {"combine_embeds": "concat",
                          "embeds_scaling": "V only",
                          "model": ["20", 0],
                          "ipadapter": ["40", 0],
                          "ipadapter_params": ["50", 0],
                          "clip_vision": ["41", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": 26, "cfg": 7.0,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["51", 0],
                         "positive": ["49", 1], "negative": ["49", 2],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "rg2", "images": ["8", 0]}},
    }
    return wf


def run(name, wf, outdir):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败: ' + str(r)[:300]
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
                                          str(m[1].get('exception_message'))[:200])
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
    print('=' * 76)
    print('双人区域 IP-Adapter 测试')
    print('=' * 76)

    # 双人骨架
    from SD15跑40镜 import two_people_poses, draw_two
    poses = two_people_poses()
    pose_path = os.path.join(WORK, 'two_people.png')
    draw_two(poses, W, H, pose_path)
    pose_up = upload_file(pose_path, 'pair_pose.png')['name']

    # 左右蒙版
    lm = os.path.join(WORK, 'mask_left.png')
    rm = os.path.join(WORK, 'mask_right.png')
    make_side_mask(W, H, 'left', lm)
    make_side_mask(W, H, 'right', rm)
    lm_up = upload_file(lm, 'mask_left.png')['name']
    rm_up = upload_file(rm, 'mask_right.png')['name']

    # 参考图（裁脸版更干净）
    CROPS = os.path.join(HERE, '_裁脸参考图')
    ly = upload_file(os.path.join(CHARS, '林越_2.png'), 'ly_full.png')['name']
    yb = upload_file(os.path.join(CHARS, '月白_2.png'), 'yb_full.png')['name']

    print('骨架/蒙版/参考图已上传')
    print()

    for w in (0.60, 0.75, 0.90):
        wf = build_wf(pose_up, None, None, lm_up, rm_up, ly, yb,
                      20261501, ipa_w=w)
        p, info = run('R_w%.2f' % w, wf, OUT)
        if p:
            print('  权重 %.2f  %.0fs' % (w, info))
        else:
            print('  权重 %.2f  失败: %s' % (w, str(info)[:180]))

    print()
    print('输出:', OUT)
