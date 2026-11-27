# -*- coding: utf-8 -*-
"""双人镜 IPAdapterBatch 验证：4 张"""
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
OUT = r'D:\deepseek文件区\manju\_双人一致性验证'
CHARS_DIR = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
os.makedirs(OUT, exist_ok=True)

REF_YB = os.path.join(CHARS_DIR, '月白_2.png')
REF_LY = os.path.join(CHARS_DIR, '林越_1.png')
W, H = config.SDXL_DRAFT_W, config.SDXL_DRAFT_H

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, bed, sofa, "
       "extra person, three people, crowd, multiple views")

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "

TESTS = [
    ('D1_中景双人',
     "2people, one girl one boy, inside an old chinese room, mud walls, wooden beams, "
     "paper window, low wooden table, a girl in beige hanfu on the left, "
     "a boy in jade green hanfu on the right, "
     "both adults, same height, medium shot, waist up, warm lamplight"),
    ('D2_远景双人',
     "2people, one girl one boy, chinese courtyard at night, wooden gate, snow covered ground, "
     "a girl in beige hanfu on the left, a boy in jade green hanfu on the right, "
     "both adults, wide shot, falling snow"),
    ('D3_过肩',
     "2people, one girl one boy, over the shoulder shot, "
     "girl in beige hanfu in foreground, boy in jade green hanfu facing her, "
     "inside an old chinese room, warm lamplight, medium shot"),
    ('D4_面对面',
     "2people, one girl one boy, standing face to face, talking, "
     "girl in beige hanfu on the left, boy in jade green hanfu on the right, "
     "inside an old chinese room, paper window, warm lamplight, medium shot"),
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
        print('  提交失败', str(r)[:300])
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
                        print('  错误节点:', m[1].get('node_type'))
                        print('  错误:', str(m[1].get('exception_message'))[:250])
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
    if not is_alive():
        print('ComfyUI 没启动')
        sys.exit(1)

    print('=' * 72)
    print('双人镜 IPAdapterBatch 验证（2 张参考图）')
    print('=' * 72)

    ny = upload_image(REF_YB, 'ref_yb.png').get('name', 'ref_yb.png')
    nl = upload_image(REF_LY, 'ref_ly.png').get('name', 'ref_ly.png')
    print('参考图: %s / %s' % (ny, nl))

    for k, (name, desc) in enumerate(TESTS):
        wf = build_sdxl_workflow(ref_image=[ny, nl])
        wf["6"]["inputs"]["text"] = STYLE + desc
        wf["7"]["inputs"]["text"] = NEG
        wf["3"]["inputs"]["seed"] = 660001 + k
        wf["5"]["inputs"]["width"] = W
        wf["5"]["inputs"]["height"] = H
        run(name, wf)

    print()
    print('输出:', OUT)
