# -*- coding: utf-8 -*-
"""IP-Adapter 角色一致性验证：8 镜（两个角色 × 4 个场景/景别）"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import (build_prompts, build_sdxl_workflow,
                             generate_one, is_alive)
import manju.config as config

HOST = 'http://127.0.0.1:8188'
OUT = r'D:\deepseek文件区\manju\_一致性验证8镜'
CHARS_DIR = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\chars'
os.makedirs(OUT, exist_ok=True)

REF_FILES = {
    '月白': os.path.join(CHARS_DIR, '月白_2.png'),
    '林越': os.path.join(CHARS_DIR, '林越_1.png'),
}

W, H = config.SDXL_DRAFT_W, config.SDXL_DRAFT_H

NEG = ("lowres, bad anatomy, bad hands, extra fingers, deformed face, "
       "watermark, text, signature, logo, photo, photorealistic, 3d render, "
       "japanese room, tatami, torii, modern room, modern furniture, bed, sofa, "
       "extra person, three people, crowd, multiple views")

# (编号, 角色, 提示词)
TESTS = [
    ('YB_1中景', '月白',
     "1girl, inside an old chinese room, mud walls, wooden beams, paper window, "
     "medium shot, waist up, warm lamplight"),
    ('YB_2特写', '月白',
     "1girl, close-up portrait, face fills the frame, "
     "warm lamplight, ancient chinese room background"),
    ('YB_3全身', '月白',
     "1girl, standing full body, chinese courtyard, wooden gate, snow on ground, "
     "wide shot, cold blue night"),
    ('YB_4低头', '月白',
     "1girl, looking down, lowered eyes, medium close-up, chest up, "
     "soft warm light, ancient chinese room"),

    ('LY_1中景', '林越',
     "1boy, inside an old chinese room, mud walls, wooden beams, paper window, "
     "medium shot, waist up, warm lamplight"),
    ('LY_2特写', '林越',
     "1boy, close-up portrait, face fills the frame, "
     "warm lamplight, ancient chinese room background"),
    ('LY_3全身', '林越',
     "1boy, standing full body, outside a chinese courtyard gate at night, snow covered ground, "
     "wide shot, falling snow"),
    ('LY_4侧脸', '林越',
     "1boy, side profile, looking away, medium close-up, "
     "warm candlelight from the side"),
]

STYLE = "masterpiece, best quality, very aesthetic, absurdres, anime style, "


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


def run(name, wf, outdir):
    t0 = time.time()
    r = post('/prompt', {'prompt': wf})
    pid = r.get('prompt_id')
    if not pid:
        print('  提交失败', str(r)[:200])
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
            dst = os.path.join(outdir, name + '.png')
            urllib.request.urlretrieve('%s/view?%s' % (HOST, q), dst)
            print('  %-12s %.0f 秒' % (name, time.time() - t0))
            return dst
    print('  超时')
    return None


if __name__ == '__main__':
    if not is_alive():
        print('ComfyUI 没启动')
        sys.exit(1)

    print('=' * 72)
    print('IP-Adapter 一致性验证 8 镜   weight=%.2f' % config.SDXL_IPADAPTER_WEIGHT)
    print('=' * 72)

    # 上传两张参考图
    ref_names = {}
    for cname, p in REF_FILES.items():
        if not os.path.exists(p):
            print('缺参考图:', p)
            sys.exit(1)
        up = upload_image(p, 'ref_%s.png' % ('yb' if cname == '月白' else 'ly'))
        ref_names[cname] = up.get('name', 'ref_%s.png' % cname)
        print('参考图 %s -> %s' % (cname, ref_names[cname]))

    print()
    for k, (name, cname, desc) in enumerate(TESTS):
        pos = STYLE + desc
        wf = build_sdxl_workflow(ref_image=ref_names[cname])
        # 写入提示词 / seed / 尺寸
        wf["6"]["inputs"]["text"] = pos
        wf["7"]["inputs"]["text"] = NEG
        wf["3"]["inputs"]["seed"] = 990001 + k
        wf["5"]["inputs"]["width"] = W
        wf["5"]["inputs"]["height"] = H
        run(name, wf, OUT)

    print()
    print('输出:', OUT)
