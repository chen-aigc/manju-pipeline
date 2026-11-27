# -*- coding: utf-8 -*-
"""SD1.5 完整管线：LoRA + ControlNet（锁构图）+ IP-Adapter（锁角色）

这是本次探索验证出的正确组合：
    Counterfeit-V2.5  底模（2GB，显存富余）
    + hanfuSong LoRA  古风风格
    + OpenPose CN     锁构图（已验证生效）
    + IP-Adapter SD1.5 锁角色长相

骨架按 shot_type 自动选择（用 headlock.profile 的参数换算全身比例）。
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

from manju.headlock.profile import get_profile, describe
from manju import image_gen

HOST = 'http://127.0.0.1:8188'
CKPT = 'Counterfeit-V2.5_fp16.safetensors'
LORA = 'hanfuSong.safetensors'
CN_MODEL = 'control_v11p_sd15_openpose_fp16.safetensors'
IPADAPTER = 'ip-adapter_sd15.bin'
CLIP_VISION = 'CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors'

W, H = 512, 768
STEPS, CFG = 26, 7.0

COLORS = [
    (255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0),
    (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
    (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255),
    (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255),
    (255, 0, 170), (255, 0, 85),
]

FULL_LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
              (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
              (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]


# ============================================================================
# 镜头语言（光学术语）
# ----------------------------------------------------------------------------
# AI 生成默认带广角倾向，导致脸变形、背景透视诡异。
# 显式指定焦距，能得到更接近电影镜头的比例关系。
#   24mm 广角  → 环境开阔但会畸变
#   35mm 小广角→ 接近人眼
#   50mm 标准  → 最自然，正反打/对话
#   60mm 中长焦→ 半身突出，背景略虚
#   85mm+ 长焦 → 特写，虚化强
# ============================================================================
LENS_MAP = {
    "远景": "24mm lens, deep focus, wide angle, everything in focus",
    "中景": "50mm lens, f/4, medium shot, natural perspective",
    "近景": "60mm lens, f/2.8, shallow depth of field, background slightly blurred",
    "特写": "85mm lens, f/1.8, very shallow depth of field, background blurred",
    "过肩": "50mm lens, f/2.8, over the shoulder, foreground blurred",
    "空镜": "24mm lens, deep focus, wide angle",
    "死物": "100mm lens, f/2.8, macro, very shallow depth of field",
}


def lens_for_shot(shot_type):
    return LENS_MAP.get(shot_type, "50mm lens, f/4")





def pose_for_shot(shot_type, npc=1, w=W, h=H):
    """按镜头类型生成全身骨架坐标（归一化）

    用 profile 的头部参数推导整体取景：
        头越小 → 人物在画面中越小 → 远景
        头越大 → 越近
    人物的"身高"按 7 头身估算。
    """
    prof = get_profile(shot_type, npc)
    cx = prof["cx"]
    cy = prof["cy"]
    head_h = prof["size"]          # 头高占画面高的比例

    if head_h <= 0:
        return None                # 空镜/死物不画人

    # 7 头身：整个人高 = 7 * head_h
    body_h = head_h * 7.0
    head_center = cy
    top = head_center - head_h * 0.5          # 头顶
    bottom = min(1.0, top + body_h)           # 脚底

    span = bottom - top
    head_y = top + span * 0.06
    neck_y = top + span * 0.13
    sh_y = top + span * 0.17
    hip_y = top + span * 0.48
    knee_y = top + span * 0.71
    ankle_y = bottom - span * 0.02

    # 肩宽/髋宽按头高换算，保持身体比例
    sh_dx = head_h * 0.85
    hip_dx = head_h * 0.62
    elbow_dx = head_h * 0.95
    foot_dx = head_h * 0.50

    pts = [None] * 18
    pts[0] = (cx, head_y)
    pts[1] = (cx, neck_y)
    pts[2] = (cx - sh_dx, sh_y)
    pts[3] = (cx - elbow_dx, sh_y + span * 0.18)
    pts[4] = (cx - elbow_dx * 1.05, hip_y - span * 0.04)
    pts[5] = (cx + sh_dx, sh_y)
    pts[6] = (cx + elbow_dx, sh_y + span * 0.18)
    pts[7] = (cx + elbow_dx * 1.05, hip_y - span * 0.04)
    pts[8] = (cx - hip_dx, hip_y)
    pts[9] = (cx - hip_dx * 1.05, knee_y)
    pts[10] = (cx - foot_dx, ankle_y)
    pts[11] = (cx + hip_dx, hip_y)
    pts[12] = (cx + hip_dx * 1.05, knee_y)
    pts[13] = (cx + foot_dx, ankle_y)
    pts[14] = (cx - head_h * 0.12, head_y - head_h * 0.02)
    pts[15] = (cx + head_h * 0.12, head_y - head_h * 0.02)
    pts[16] = (cx - head_h * 0.28, head_y)
    pts[17] = (cx + head_h * 0.28, head_y)
    return pts, prof


def draw_pose(pts, w, h, out_path, stick=8, radius=5):
    im = Image.new('RGB', (w, h), (0, 0, 0))
    d = ImageDraw.Draw(im)
    px = [(None if p is None else (int(p[0] * w), int(p[1] * h))) for p in pts]
    for a, b in FULL_LIMBS:
        if a >= len(px) or b >= len(px):
            continue
        if px[a] is None or px[b] is None:
            continue
        d.line([px[a], px[b]], fill=COLORS[b], width=stick)
    for i, p in enumerate(px):
        if p is None or i >= len(COLORS):
            continue
        d.ellipse([p[0] - radius, p[1] - radius,
                   p[0] + radius, p[1] + radius], fill=COLORS[i])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    im.save(out_path)
    return out_path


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


def build_wf(pos, neg, seed, pose_name=None,
             lora_w=0.8, cn_strength=1.0, cn_end=0.9,
             ref_name=None, ipa_w=0.75):
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "20": {"class_type": "LoraLoader",
               "inputs": {"lora_name": LORA, "strength_model": lora_w,
                          "strength_clip": lora_w,
                          "model": ["4", 0], "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["20", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["20", 1]}},
    }
    model_ref = ["20", 0]
    # IP-Adapter（锁角色）
    if ref_name:
        wf["10"] = {"class_type": "IPAdapterModelLoader",
                    "inputs": {"ipadapter_file": IPADAPTER}}
        wf["11"] = {"class_type": "CLIPVisionLoader",
                    "inputs": {"clip_name": CLIP_VISION}}
        wf["12"] = {"class_type": "LoadImage",
                    "inputs": {"image": ref_name, "upload": "image"}}
        wf["13"] = {"class_type": "IPAdapterAdvanced",
                    "inputs": {"weight": ipa_w, "weight_type": "linear",
                               "combine_embeds": "concat",
                               "start_at": 0.0, "end_at": 0.85,
                               "embeds_scaling": "V only",
                               "model": ["20", 0], "ipadapter": ["10", 0],
                               "image": ["12", 0], "clip_vision": ["11", 0]}}
        model_ref = ["13", 0]

    pos_ref, neg_ref = ["6", 0], ["7", 0]
    # ControlNet（锁构图）
    if pose_name:
        wf["30"] = {"class_type": "LoadImage",
                    "inputs": {"image": pose_name, "upload": "image"}}
        wf["31"] = {"class_type": "ControlNetLoader",
                    "inputs": {"control_net_name": CN_MODEL}}
        wf["32"] = {"class_type": "ControlNetApplyAdvanced",
                    "inputs": {"strength": cn_strength,
                               "start_percent": 0.0, "end_percent": cn_end,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "control_net": ["31", 0], "image": ["30", 0]}}
        pos_ref, neg_ref = ["32", 0], ["32", 1]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": pos_ref, "negative": neg_ref,
                          "latent_image": ["5", 0]}}
    wf["8"] = {"class_type": "VAEDecode",
               "inputs": {"samples": ["3", 0], "vae": ["4", 2]}}
    wf["9"] = {"class_type": "SaveImage",
               "inputs": {"filename_prefix": "s15full", "images": ["8", 0]}}
    return wf


def run(name, wf, outdir):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        return None, '提交失败: ' + str(r)[:220]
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
                                          str(m[1].get('exception_message'))[:160])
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
    OUT = os.path.join(HERE, '_SD15完整管线')
    WORK = os.path.join(HERE, '_SD15骨架')
    CROPS = os.path.join(HERE, '_裁脸参考图')
    CHARS = os.path.join(HERE, 'projects', '断剑月白', 'chapter_001', 'chars')
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)

    print('=' * 76)
    print('SD1.5 完整管线：LoRA + ControlNet + IP-Adapter')
    print('=' * 76)

    ref = upload_file(os.path.join(CROPS, 'head_月白_2.png'), 'yb_s15.png')['name']

    YB = ("masterpiece, best quality, anime style, 1girl, solo, brown hair, "
          "low ponytail, beige hanfu, cross-collar robe, ancient chinese room, "
          "wooden beams, warm lamplight, detailed face, standing")

    NEG = ("lowres, bad anatomy, bad hands, extra fingers, worst quality, "
           "watermark, text, signature, modern clothes, japanese kimono, "
           "multiple people, crowd, deformed face")

    # 测 5 个景别
    for st in ("远景", "中景", "近景", "特写", "过肩"):
        res = pose_for_shot(st, 1)
        if not res:
            print('[%s] 无人物，跳过' % st)
            continue
        pts, prof = res
        print()
        print('[%s] %s' % (st, describe(prof)))

        pose_path = os.path.join(WORK, 'pose_%s.png' % st)
        draw_pose(pts, W, H, pose_path)
        pose_up = upload_file(pose_path, 'pose_%s.png' % st)['name']

        wf = build_wf(YB, NEG, 20261301, pose_up, ref_name=ref, ipa_w=0.70)
        p, info = run('F_%s' % st, wf, OUT)
        if p:
            print('    %.0fs' % info)
        else:
            print('    失败:', str(info)[:120])

    print()
    print('输出:', OUT)
