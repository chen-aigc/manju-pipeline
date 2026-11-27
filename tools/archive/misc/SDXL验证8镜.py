# -*- coding: utf-8 -*-
"""
SDXL 验证 8 镜（脚本直连 ComfyUI，不用 manju 的 SD1.5 workflow）

与 SD1.5 的差异：
  1. ckpt → animagine-xl-4.0
  2. 尺寸 832x1216（竖屏，适合短剧）
  3. 正向尾部加风格修正词，把 SDXL 的「厚涂高对比」压回细腻二次元
  4. 负向加人数约束（SDXL 爱多画人）
  5. 不加载 hanfuSong LoRA（SD1.5 专用，SDXL 用不了）
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import build_prompts

HOST = 'http://127.0.0.1:8188'
CKPT = 'animagine-xl-4.0.safetensors'
SCRIPT = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json'
OUT = r'D:\deepseek文件区\manju\_SDXL验证8镜'
os.makedirs(OUT, exist_ok=True)

# 风格修正：把厚涂压回细腻
STYLE_TAIL = ("soft anime coloring, cel shading, clean lineart, "
              "delicate colors, flat lighting")

NEG_EXTRA = ("extra person, three people, crowd, multiple extra figures, "
             "modern furniture, wooden chair, stool, bench, bed, sofa, "
             "photo, photorealistic, 3d render, heavy shadows, thick paint")

W, H, STEPS, CFG = 832, 1216, 26, 6.0

# 8 个代表镜头
TARGETS = [
    (6,  '双人中景'),
    (32, '双人中景2'),
    (7,  '近景手托道具'),
    (35, '近景针线'),
    (14, '空镜室外雪'),
    (22, '空镜室外雪2'),
    (34, '单人男性中景'),
    (40, '远景双人'),
]


def post(path, payload):
    req = urllib.request.Request(HOST + path,
                                 data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def build_wf(positive, negative, seed):
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": positive, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": negative, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": STEPS, "cfg": CFG,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "sdxlv", "images": ["8", 0]}},
    }


def run(idx, pos, neg, seed):
    wf = build_wf(pos, neg, seed)
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败:', r)
        return None
    for _ in range(900):
        time.sleep(2)
        try:
            hh = get('/history/%s' % pid)
        except Exception:
            continue
        if pid in hh:
            imgs = hh[pid].get('outputs', {}).get('9', {}).get('images', [])
            if not imgs:
                print('  无输出')
                return None
            i = imgs[0]
            q = urllib.parse.urlencode({'filename': i['filename'],
                                        'subfolder': i.get('subfolder', ''),
                                        'type': i.get('type', 'output')})
            dst = os.path.join(OUT, 'shot%02d.png' % idx)
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            print('  #%-2d %.0f 秒 -> %s' % (idx, time.time() - t0, os.path.basename(dst)))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    j = json.load(open(SCRIPT, encoding='utf-8'))
    shots = {s['index']: s for s in j['shots']}

    print('=' * 76)
    print('SDXL 验证 8 镜   模型=%s   %dx%d  steps=%d cfg=%.1f' % (CKPT, W, H, STEPS, CFG))
    print('=' * 76)

    t_all = time.time()
    recs = []
    for idx, tag in TARGETS:
        s = shots.get(idx)
        if not s:
            print('  跳过 #%d' % idx)
            continue
        pos, neg = build_prompts(s)
        # 去掉 SD1.5 的开头风格词，换成 SDXL 的
        pos = pos.replace('masterpiece, best quality, anime style, ', '')
        pos = 'masterpiece, best quality, very aesthetic, absurdres, ' + pos
        # 控制长度 + 追加风格修正
        w = pos.split()
        if len(w) > 58:
            pos = ' '.join(w[:58])
        pos = pos + ', ' + STYLE_TAIL
        neg = neg + ', ' + NEG_EXTRA
        print()
        print('#%d %s / %s  [%s]' % (idx, s['scene'], s['shot_type'], tag))
        print('  正(%d词): %s' % (len(pos.split()), pos[:140]))
        p = run(idx, pos, neg, seed=1100 + idx)
        recs.append({'index': idx, 'tag': tag, 'path': p,
                     'positive': pos, 'negative': neg})

    print()
    print('=' * 76)
    print('完成 %d/%d 张，总耗时 %.1f 分钟' % (
        sum(1 for r in recs if r['path']), len(TARGETS), (time.time() - t_all) / 60))
    json.dump(recs, open(os.path.join(OUT, '_meta.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print('输出:', OUT)
