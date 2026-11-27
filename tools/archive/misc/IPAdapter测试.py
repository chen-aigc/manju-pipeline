# -*- coding: utf-8 -*-
"""SDXL IP-Adapter 工作流 + 角色一致性测试

工作流结构：
    CheckpointLoaderSimple(Animagine XL)
      → IPAdapterModelLoader(ip-adapter-plus_sdxl_vit-h)
      → CLIPVisionLoader(CLIP-ViT-bigG-14)
      → LoadImage(参考图)
      → IPAdapterAdvanced(weight=0.75) → KSampler

⚠ 一次运行只能用一个底模，切换前必须重启 ComfyUI。
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse
import urllib.error

sys.stdout.reconfigure(encoding='utf-8')

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
IPADAPTER = 'ip-adapter-plus_sdxl_vit-h.safetensors'
CLIP_VISION = 'CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors'
OUT = r'D:\deepseek文件区\manju\_IPAdapter测试'
REF_SRC = r'D:\deepseek文件区\manju\_全量_40镜\shot30.png'

W, H, STEPS, CFG = 832, 1216, 26, 6.0

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, bed, sofa, "
       "extra person, three people, crowd")


def post(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(HOST + path, data=data,
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def upload_image(src_path, name):
    """把参考图上传到 ComfyUI 的 input 目录。"""
    with open(src_path, 'rb') as f:
        content = f.read()
    boundary = '----WebKitFormBoundary7MA4YWxkTrZu0gW'
    body = b''
    body += ('--%s\r\n' % boundary).encode()
    body += ('Content-Disposition: form-data; name="image"; filename="%s"\r\n'
             % name).encode()
    body += b'Content-Type: image/png\r\n\r\n'
    body += content
    body += b'\r\n'
    body += ('--%s\r\n' % boundary).encode()
    body += b'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
    body += ('--%s--\r\n' % boundary).encode()
    req = urllib.request.Request(
        HOST + '/upload/image', data=body,
        headers={'Content-Type': 'multipart/form-data; boundary=%s' % boundary})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def build_ipadapter_wf(positive, negative, seed, ref_name, weight=0.75):
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": positive, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": negative, "clip": ["4", 1]}},
        "10": {"class_type": "IPAdapterModelLoader",
               "inputs": {"ipadapter_file": IPADAPTER}},
        "11": {"class_type": "CLIPVisionLoader",
               "inputs": {"clip_name": CLIP_VISION}},
        "12": {"class_type": "LoadImage",
               "inputs": {"image": ref_name, "upload": "image"}},
        "13": {"class_type": "IPAdapterAdvanced",
               "inputs": {"weight": weight, "weight_type": "linear",
                          "combine_embeds": "concat",
                          "start_at": 0.0, "end_at": 1.0,
                          "embeds_scaling": "V only",
                          "model": ["4", 0],
                          "ipadapter": ["10", 0],
                          "image": ["12", 0],
                          "clip_vision": ["11", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["13", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "ipa", "images": ["8", 0]}},
    }


def run(name, wf, outdir):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败:', str(r)[:300])
        return None
    for _ in range(900):
        time.sleep(2)
        try:
            hh = get('/history/%s' % pid)
        except Exception:
            time.sleep(2)
            continue
        if pid in hh:
            st = hh[pid].get('status', {})
            if st.get('status_str') == 'error':
                print('  执行出错:', str(st.get('messages'))[:400])
                return None
            imgs = hh[pid].get('outputs', {}).get('9', {}).get('images', [])
            if not imgs:
                print('  无输出图')
                return None
            i = imgs[0]
            q = urllib.parse.urlencode({'filename': i['filename'],
                                        'subfolder': i.get('subfolder', ''),
                                        'type': i.get('type', 'output')})
            dst = os.path.join(outdir, name + '.png')
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            print('  %-26s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


# 用月白做锚点，不同场景/角度测一致性
SCENES = [
    ('01_室内中景',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "1girl, inside an old chinese room, mud walls, wooden beams, paper window, "
     "beige hanfu, brown ponytail, medium shot, waist up, warm lamplight"),
    ('02_特写',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "1girl, close-up portrait, face fills the frame, brown ponytail, beige hanfu, "
     "warm lamplight, ancient chinese room background"),
    ('03_站姿全身',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "1girl, standing full body, in a chinese courtyard, wooden gate, snow on ground, "
     "beige hanfu, brown ponytail, wide shot, cold blue night"),
    ('04_侧脸',
     "masterpiece, best quality, very aesthetic, absurdres, anime style, "
     "1girl, side profile, looking away, brown ponytail, beige hanfu, "
     "medium close-up, soft warm light"),
]


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else 'w075'
    weight = float(sys.argv[2]) if len(sys.argv) > 2 else 0.75
    outdir = os.path.join(OUT, tag)
    os.makedirs(outdir, exist_ok=True)

    print('=' * 70)
    print('IP-Adapter SDXL 测试   weight=%.2f' % weight)
    print('=' * 70)

    up = upload_image(REF_SRC, 'ref_yuebai.png')
    ref_name = up.get('name', 'ref_yuebai.png')
    print('参考图已上传:', ref_name)

    for name, pos in SCENES:
        wf = build_ipadapter_wf(pos, NEG, seed=88001, ref_name=ref_name, weight=weight)
        run(name, wf, outdir)
    print('输出:', outdir)


if __name__ == '__main__':
    main()
