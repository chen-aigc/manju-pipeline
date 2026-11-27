# -*- coding: utf-8 -*-
"""新参考图验证：4 镜（2 单人 + 1 双人 + 1 空镜）

修正点：
  · 参考图按 <角色名>_<序号> 取序号最大的一张（旧脚本取了列表第一个）
  · 输出到独立目录
"""
import sys
import os
import json
import time
import urllib.request
import urllib.parse

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

from manju.image_gen import (build_prompts, build_sdxl_workflow,
                             list_char_refs, is_alive)
import manju.config as config

HOST = 'http://127.0.0.1:8188'
OUT = r'D:\deepseek文件区\manju\_新参考图验证'
SCRIPT = r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json'
os.makedirs(OUT, exist_ok=True)

W, H = config.SDXL_DRAFT_W, config.SDXL_DRAFT_H
PICK = [9, 34, 6, 14]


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


def run(name, wf):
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
                print('  出错:', str(st.get('messages'))[:200])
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
            print('  %s %.0f 秒' % (name, time.time() - t0))
            return dst
    return None


if __name__ == '__main__':
    if not is_alive():
        print('ComfyUI 没启动')
        sys.exit(1)

    j = json.load(open(SCRIPT, encoding='utf-8'))
    shots = {s['index']: s for s in j['shots']}

    refs, pair_path = list_char_refs()
    up = {}
    for cname, p in refs.items():
        up[cname] = upload(p, 'ref_%s.png' % cname).get('name', 'ref_%s.png' % cname)
    pair_name = None
    if pair_path:
        pair_name = upload(pair_path, 'ref_pair.png').get('name', 'ref_pair.png')

    print('=' * 72)
    print('新参考图验证')
    print('  角色: %s' % ', '.join('%s→%s' % (k, v) for k, v in up.items()))
    print('  双人: %s' % pair_name)
    print('=' * 72)

    for idx in PICK:
        s = shots[idx]
        chars = [str(c).strip() for c in (s.get('characters') or [])]
        if not chars:
            ref, w = None, 0.0
        elif len(chars) >= 2:
            ref, w = pair_name, config.SDXL_IPADAPTER_WEIGHT_PAIR
        else:
            ref = up.get(chars[0])
            w = config.SDXL_IPADAPTER_WEIGHT

        pos, neg = build_prompts(s)
        wf = build_sdxl_workflow(ref_image=ref)
        if '13' in wf:
            wf['13']['inputs']['weight'] = w
        wf["6"]["inputs"]["text"] = pos
        wf["7"]["inputs"]["text"] = neg
        wf["3"]["inputs"]["seed"] = config.SDXL_BASE_SEED + idx * config.SDXL_SEED_STRIDE
        wf["5"]["inputs"]["width"] = W
        wf["5"]["inputs"]["height"] = H
        print('#%-2d %-8s %-4s ref=%s w=%.2f' % (idx, s['scene'],
                                                 s['shot_type'], ref or '无', w))
        run('shot%02d' % idx, wf)

    print()
    print('输出:', OUT)
