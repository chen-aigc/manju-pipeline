# -*- coding: utf-8 -*-
"""C 方案：先生成正确的「双人参考图」，再用它做双人镜的 IP-Adapter 锚点

思路：
  ① 先用 IP-Adapter（月白单图）+ 强提示词，生成一张"两人同框且都对"的图
  ② 挑最好的那张，作为后续所有双人镜的参考
  ③ 后续双人镜 ref_image = 这张双人图（单张，走 IPAdapterAdvanced）
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import build_sdxl_workflow, is_alive
import manju.config as config

HOST = 'http://127.0.0.1:8188'
OUT = r'D:\deepseek文件区\manju\_双人参考图生成'
CHARS_DIR = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
os.makedirs(OUT, exist_ok=True)

REF_YB = os.path.join(CHARS_DIR, '月白_2.png')
W, H = config.SDXL_DRAFT_W, config.SDXL_DRAFT_H

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, bed, sofa, "
       "three people, crowd, multiple views, two girls, 2girls, female only")

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "

# 强提示：把"一男一女"写死，并明确各自外观
PROMPTS = [
    ('R1',
     "2people, one girl one boy, exactly two people, "
     "a young woman with brown ponytail in beige hanfu standing on the left, "
     "a young man with black spiky hair in jade green hanfu standing on the right, "
     "both adults, same height, facing each other, "
     "inside an old chinese room, mud walls, wooden beams, paper window, warm lamplight, "
     "medium shot, waist up, detailed faces"),
    ('R2',
     "2people, one male one female, a boy and a girl, "
     "girl with long brown hair in cream hanfu on the left, "
     "boy with messy black hair in dark green hanfu on the right, "
     "both standing side by side, front view, calm expressions, "
     "plain light background, soft even lighting, full body visible, "
     "clean character reference sheet"),
    ('R3',
     "2people, one girl one boy, "
     "(1girl:1.2) brown ponytail beige hanfu, (1boy:1.2) black spiky hair jade green hanfu, "
     "standing together in an old chinese room, wooden beams, paper window, "
     "medium shot, both faces clearly visible, warm light"),
    ('R4',
     "two characters, one female one male, "
     "female character left: young woman, brown hair ponytail, beige hanfu, "
     "male character right: young man, black spiky hair, jade green hanfu, "
     "full body, standing, front view, plain white background, "
     "anime character design sheet, clear outlines"),
]


def post(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def get(path):
    return json.loads(urllib.request.urlopen(HOST + path, timeout=30).read())


def upload_image(src_path, name):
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
                print('  出错:', str(st.get('messages'))[:250])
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
            print('  %-6s %.0f 秒' % (name, time.time() - t0))
            return dst
    return None


if __name__ == '__main__':
    if not is_alive():
        print('ComfyUI 没启动')
        sys.exit(1)

    print('=' * 72)
    print('C 方案 步骤①：生成双人参考图（4 个候选）')
    print('=' * 72)

    ny = upload_image(REF_YB, 'ref_yb.png').get('name', 'ref_yb.png')
    print('月白参考图:', ny)

    for k, (name, desc) in enumerate(PROMPTS):
        # 用月白单图做 IP-Adapter，避免纯提示词又画成两个女生
        wf = build_sdxl_workflow(ref_image=ny)
        # 双人镜参考图权重略低，避免被"单人构图"带偏
        if '13' in wf:
            wf['13']['inputs']['weight'] = 0.55
        wf["6"]["inputs"]["text"] = STYLE + desc
        wf["7"]["inputs"]["text"] = NEG
        wf["3"]["inputs"]["seed"] = 720100 + k
        wf["5"]["inputs"]["width"] = W
        wf["5"]["inputs"]["height"] = H
        run(name, wf)

    print()
    print('输出:', OUT)
