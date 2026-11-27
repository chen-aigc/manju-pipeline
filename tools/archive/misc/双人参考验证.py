# -*- coding: utf-8 -*-
"""C 方案 步骤②：用 R2（正确的双人图）作为双人镜的 IP-Adapter 参考"""
import sys
import os
import json
import time
import shutil
import urllib.request
import urllib.parse

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import build_sdxl_workflow, is_alive
import manju.config as config

HOST = 'http://127.0.0.1:8188'
OUT = r'D:\deepseek文件区\manju\_双人参考验证'
CHARS_DIR = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
os.makedirs(OUT, exist_ok=True)

# 把 R2 正式收进 chars 目录
R2_SRC = r'D:\deepseek文件区\manju\_双人参考图生成\R2.png'
PAIR_REF = os.path.join(CHARS_DIR, '双人_月白林越.png')
shutil.copy2(R2_SRC, PAIR_REF)

W, H = config.SDXL_DRAFT_W, config.SDXL_DRAFT_H

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, bed, sofa, "
       "three people, crowd, multiple views, two girls, 2girls")

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "

TESTS = [
    ('P1_中景',
     "2people, one girl one boy, inside an old chinese room, mud walls, wooden beams, "
     "paper window, warm lamplight, medium shot, waist up"),
    ('P2_远景',
     "2people, one girl one boy, chinese courtyard at night, wooden gate, "
     "snow covered ground, wide shot, falling snow"),
    ('P3_过肩',
     "2people, over the shoulder shot, inside an old chinese room, "
     "warm lamplight, medium shot"),
    ('P4_面对面',
     "2people, one girl one boy, standing face to face, talking, "
     "inside an old chinese room, paper window, warm lamplight, medium shot"),
]

WEIGHT = 0.70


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
            print('  %-10s %.0f 秒' % (name, time.time() - t0))
            return dst
    return None


if __name__ == '__main__':
    if not is_alive():
        print('ComfyUI 没启动')
        sys.exit(1)

    print('=' * 72)
    print('C 方案验证：用双人图 R2 作参考  weight=%.2f' % WEIGHT)
    print('=' * 72)
    print('双人参考图已保存:', PAIR_REF)

    np_ = upload_image(PAIR_REF, 'ref_pair.png').get('name', 'ref_pair.png')
    print('已上传:', np_)
    print()

    for k, (name, desc) in enumerate(TESTS):
        wf = build_sdxl_workflow(ref_image=np_)
        if '13' in wf:
            wf['13']['inputs']['weight'] = WEIGHT
        wf["6"]["inputs"]["text"] = STYLE + desc
        wf["7"]["inputs"]["text"] = NEG
        wf["3"]["inputs"]["seed"] = 730100 + k
        wf["5"]["inputs"]["width"] = W
        wf["5"]["inputs"]["height"] = H
        run(name, wf)

    print()
    print('输出:', OUT)
