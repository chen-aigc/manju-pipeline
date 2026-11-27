# -*- coding: utf-8 -*-
"""SD1.5 + OpenPose ControlNet 有效性测试（决定性验证）

如果这次 ControlNet 仍然无效，说明锁构图这条路彻底走不通。

对比基准：同一骨架，跑「开 ControlNet」和「关 ControlNet」两组，
          如果两者画面明显不同，说明 ControlNet 生效。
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

from manju.headlock.profile import get_profile
from manju.headlock.skeleton import make_skeleton, head_points, draw_head_skeleton, LIMBS, C
from PIL import Image, ImageDraw

HOST = 'http://127.0.0.1:8188'
CKPT = 'Counterfeit-V2.5_fp16.safetensors'
LORA = 'hanfuSong.safetensors'
CN_MODEL = 'control_v11p_sd15_openpose_fp16.safetensors'

W, H = 512, 768
STEPS, CFG = 24, 7.0

POS_BASE = "masterpiece, best quality, anime style"
POS_SUBJ = ("1girl, brown hair, low ponytail, beige chinese hanfu, "
            "ancient chinese room interior, wooden beams, warm lamplight")
NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
       "watermark, text, signature, modern clothes, japanese kimono, "
       "multiple people, crowd")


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


def build_full_body_pose(cx=0.5, top=0.16, bottom=0.90, w=W, h=H):
    """SD1.5 用的全身骨架"""
    span = bottom - top
    head_y = top + span * 0.06
    neck_y = top + span * 0.15
    sh_y = top + span * 0.19
    hip_y = top + span * 0.52
    knee_y = top + span * 0.73
    ankle_y = bottom - span * 0.02
    sh_dx = 0.075
    hip_dx = 0.055
    foot_dx = 0.045
    pts = [None] * 18
    pts[0] = (cx, head_y)
    pts[1] = (cx, neck_y)
    pts[2] = (cx - sh_dx, sh_y)
    pts[3] = (cx - sh_dx * 1.05, sh_y + span * 0.20)
    pts[4] = (cx - sh_dx * 1.10, hip_y - span * 0.06)
    pts[5] = (cx + sh_dx, sh_y)
    pts[6] = (cx + sh_dx * 1.05, sh_y + span * 0.20)
    pts[7] = (cx + sh_dx * 1.10, hip_y - span * 0.06)
    pts[8] = (cx - hip_dx, hip_y)
    pts[9] = (cx - hip_dx * 1.05, knee_y)
    pts[10] = (cx - foot_dx, ankle_y)
    pts[11] = (cx + hip_dx, hip_y)
    pts[12] = (cx + hip_dx * 1.05, knee_y)
    pts[13] = (cx + foot_dx, ankle_y)
    pts[14] = (cx - 0.018, head_y - span * 0.005)
    pts[15] = (cx + 0.018, head_y - span * 0.005)
    pts[16] = (cx - 0.035, head_y)
    pts[17] = (cx + 0.035, head_y)
    return pts, w, h


def draw_full_pose(pts, w, h, out_path):
    # 完整 18 点 OpenPose 配色
    COLORS = [
        (255,0,0),(255,85,0),(255,170,0),(255,255,0),
        (170,255,0),(85,255,0),(0,255,0),(0,255,85),
        (0,255,170),(0,255,255),(0,170,255),(0,85,255),
        (0,0,255),(85,0,255),(170,0,255),(255,0,255),
        (255,0,170),(255,0,85)]
    FULL_LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
                  (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
                  (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]
    im = Image.new('RGB', (w, h), (0, 0, 0))
    d = ImageDraw.Draw(im)
    px = [(None if p is None else (int(p[0] * w), int(p[1] * h))) for p in pts]
    for a, b in FULL_LIMBS:
        if px[a] is None or px[b] is None:
            continue
        d.line([px[a], px[b]], fill=COLORS[b], width=8)
    for i, p in enumerate(px):
        if p is None:
            continue
        d.ellipse([p[0]-5, p[1]-5, p[0]+5, p[1]+5], fill=COLORS[i])
    im.save(out_path)
    return out_path


def build_wf(pose_name, seed, use_cn=True, cn_strength=1.0, cn_end=1.0):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "20": {"class_type": "LoraLoader",
               "inputs": {"lora_name": LORA, "strength_model": 0.8,
                          "strength_clip": 0.8,
                          "model": ["4", 0], "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POS_BASE + ", " + POS_SUBJ, "clip": ["20", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEG, "clip": ["20", 1]}},
    }
    pos_ref = ["6", 0]
    neg_ref = ["7", 0]
    if use_cn:
        wf["30"] = {"class_type": "LoadImage",
                    "inputs": {"image": pose_name, "upload": "image"}}
        wf["31"] = {"class_type": "ControlNetLoader",
                    "inputs": {"control_net_name": CN_MODEL}}
        wf["32"] = {"class_type": "ControlNetApplyAdvanced",
                    "inputs": {"strength": cn_strength,
                               "start_percent": 0.0, "end_percent": cn_end,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref = ["32", 0]
        neg_ref = ["32", 1]
    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": ["20", 0],
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "s15cn", "images": ["8", 0]}}
    return wf


def run(name, wf, outdir):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败: ' + str(r)[:250]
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
    OUT = os.path.join(HERE, '_SD15_CN测试')
    WORK = os.path.join(HERE, '_SD15_CN工作区')
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)

    print('=' * 74)
    print('SD1.5 + OpenPose ControlNet 有效性测试')
    print('=' * 74)

    # 1) 全身骨架
    pts, w, h = build_full_body_pose()
    pose_path = os.path.join(WORK, 'full_body.png')
    draw_full_pose(pts, w, h, pose_path)
    pose_up = upload_file(pose_path, 'full_body.png')['name']
    print('全身骨架已生成:', pose_path)

    # 2) 对照组：不开 CN / 开 CN
    tests = [
        ('A_无CN', False, 1.0, 1.0),
        ('B_CN_s1.0', True, 1.0, 1.0),
        ('C_CN_s1.5', True, 1.5, 1.0),
        ('D_CN_s1.0_end0.8', True, 1.0, 0.8),
    ]
    for name, use_cn, strength, end in tests:
        wf = build_wf(pose_up, 777001, use_cn=use_cn,
                      cn_strength=strength, cn_end=end)
        p, info = run(name, wf, OUT)
        if p:
            print('  %-18s %.0fs' % (name, info))
        else:
            print('  %-18s 失败: %s' % (name, str(info)[:110]))

    print()
    print('输出:', OUT)
    print()
    print('判定标准：B/C/D 与 A 差异明显 → ControlNet 生效')
