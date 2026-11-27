# -*- coding: utf-8 -*-
"""对比 2.5-flash vs 2.0-mini（同一张图同一条 prompt）。"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'
OUT = Path(r'D:\deepseek文件区\manju\_ark_compare')
OUT.mkdir(exist_ok=True)

# 用上次生成的月白图（本地已有）
IMG_LOCAL = Path(r'D:\deepseek文件区\manju\_ark_test\first_frame.png')

if not IMG_LOCAL.exists():
    print("❌ 找不到本地图:", IMG_LOCAL)
    sys.exit(1)

print("=" * 74)
print("视频模型对比：2.5-flash vs 2.0-mini")
print("=" * 74)
print()
print("输入图:", IMG_LOCAL.name,
      "%.0f KB" % (IMG_LOCAL.stat().st_size / 1024))
print()

# 先上传图到方舟拿 URL（或者用 base64）
import base64

raw = IMG_LOCAL.read_bytes()
data_uri = 'data:image/png;base64,' + base64.b64encode(raw).decode()

PROMPT = '镜头缓慢推进，雪花飘落，女子侧脸被灯光照亮'

MODELS = [
    ('doubao-seedance-2-5-flash-261115', '2.5-flash', True),
    ('doubao-seedance-2-0-mini-260615', '2.0-mini', False),
]


def submit(model, use_top_fields):
    """提交任务。2.5 用顶层字段，2.0 用 text 内嵌参数。"""
    if use_top_fields:
        payload = {
            'model': model,
            'content': [
                {'type': 'text', 'text': PROMPT},
                {'type': 'image_url',
                 'image_url': {'url': data_uri},
                 'role': 'first_frame'},
            ],
            'ratio': 'adaptive',
            'duration': 4,
            'resolution': '720p',
        }
    else:
        payload = {
            'model': model,
            'content': [
                {'type': 'text',
                 'text': PROMPT + ' --ratio adaptive --duration 4 --res 720p'},
                {'type': 'image_url',
                 'image_url': {'url': data_uri},
                 'role': 'first_frame'},
            ],
        }

    req = urllib.request.Request(
        BASE + '/contents/generations/tasks',
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={'Authorization': 'Bearer ' + KEY,
                 'Content-Type': 'application/json'},
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            d = json.loads(r.read().decode())
        return d.get('id'), None
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:300]
        try:
            obj = json.loads(body)
            return None, obj.get('error', {}).get('message', body)
        except Exception:
            return None, body
    except Exception as e:
        return None, repr(e)[:100]


def wait(tid, timeout=300):
    for i in range(timeout // 5):
        time.sleep(5)
        req = urllib.request.Request(
            BASE + '/contents/generations/tasks/' + tid,
            headers={'Authorization': 'Bearer ' + KEY}, method='GET')
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode())
        except Exception:
            continue
        st = d.get('status', '')
        if st == 'succeeded':
            return d
        elif st in ('failed', 'cancelled'):
            return d
    return None


results = []

for model, label, top_fields in MODELS:
    print("-" * 74)
    print(label)
    print("  model:", model)
    print("  参数方式:", "顶层字段" if top_fields else "text 内嵌")

    t0 = time.time()
    tid, err = submit(model, top_fields)

    if not tid:
        print("  ❌ 提交失败:", str(err)[:200])
        results.append((label, None, None, 0))
        print()
        continue

    print("  task:", tid)
    print("  等待中...")

    d = wait(tid)
    elapsed = time.time() - t0

    if d and d.get('status') == 'succeeded':
        url = (d.get('content') or {}).get('video_url', '')
        usage = d.get('usage') or {}
        tokens = usage.get('completion_tokens', 0)
        print("  ✅ 完成  耗时 %.0f 秒  tokens: %s"
              % (elapsed, tokens))

        # 下载
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                data = r.read()
            vpath = OUT / ('%s.mp4' % label.replace('.', '_'))
            vpath.write_bytes(data)
            print("  ✅ 下载 %.1f MB → %s"
                  % (len(data) / 1e6, vpath.name))
            results.append((label, vpath, tokens, elapsed))
        except Exception as e:
            print("  ❌ 下载失败:", e)
            results.append((label, None, tokens, elapsed))
    else:
        err = (d or {}).get('error', 'timeout') if d else 'timeout'
        print("  ❌ 失败:", str(err)[:200])
        results.append((label, None, None, elapsed))

    print()

print("=" * 74)
print("对比结果")
print("=" * 74)
print()
print("  模型          耗时       tokens    大小")
print("  " + "-" * 60)
for label, path, tokens, elapsed in results:
    if path:
        print("  %-12s  %4.0f 秒   %-9s  %.1f MB"
              % (label, elapsed, tokens, path.stat().st_size / 1e6))
    else:
        print("  %-12s  %4.0f 秒   失败" % (label, elapsed))

print()

# 估算成本
print("成本估算（46 元/百万 tokens）:")
for label, path, tokens, elapsed in results:
    if tokens:
        cost = tokens / 1e6 * 46
        print("  %-12s  %d tokens → ¥%.3f" % (label, tokens, cost))

print()
print("输出:", OUT)
