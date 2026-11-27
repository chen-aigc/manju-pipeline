# -*- coding: utf-8 -*-
"""按官方文档重测 2.5 首帧生视频。

关键：参数不应该写在 text 里的 --xxx，而是顶层字段。
"""
import json
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

KEY = getattr(config, 'ARK_API_KEY', '')
BASE = 'https://ark.cn-beijing.volces.com/api/v3'
MODEL = 'doubao-seedance-2-5-flash-261115'

# 用刚才那张月白的图
IMG_URL = ('https://ark-acg-cn-beijing.tos-cn-beijing.volces.com/'
           'doubao-seedream-5-5/57ef2d6')


def submit(label, payload):
    print("-" * 72)
    print(label)
    print("  payload 关键字段:")
    for k in ('model', 'ratio', 'duration', 'resolution', 'mode'):
        if k in payload:
            print("    %-12s %r" % (k, payload[k]))
    print("    content 类型:", [c.get('type') for c in payload['content']])

    req = urllib.request.Request(
        BASE + '/contents/generations/tasks',
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers={
            'Authorization': 'Bearer ' + KEY,
            'Content-Type': 'application/json',
        },
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode())
        tid = d.get('id', '')
        print("  ✅ 提交成功:", tid)
        return tid
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:300]
        print("  ❌ HTTP %d: %s" % (e.code, body))
        return None
    except Exception as e:
        print("  ❌", repr(e)[:150])
        return None


def wait_task(tid, timeout=180):
    """等任务完成，返回视频 URL。"""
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
            return (d.get('content') or {}).get('video_url', ''), d
        elif st in ('failed', 'cancelled'):
            return None, d
    return None, None


# ================================================================
# 方案 A: 顶层字段（推荐）
# ================================================================
payload_a = {
    'model': MODEL,
    'content': [
        {'type': 'text', 'text': '镜头缓慢推进，雪花飘落，女子侧脸被灯光照亮'},
        {'type': 'image_url',
         'image_url': {'url': IMG_URL},
         'role': 'first_frame'},
    ],
    'ratio': 'adaptive',
    'duration': 4,
    'resolution': '720p',
}

# ================================================================
# 方案 B: text 里带 --xxx（我之前用的）
# ================================================================
payload_b = {
    'model': MODEL,
    'content': [
        {'type': 'text',
         'text': '镜头缓慢推进，雪花飘落 --ratio adaptive --duration 4 --res 720p'},
        {'type': 'image_url',
         'image_url': {'url': IMG_URL},
         'role': 'first_frame'},
    ],
}

# ================================================================
# 方案 C: 不写 role
# ================================================================
payload_c = {
    'model': MODEL,
    'content': [
        {'type': 'text', 'text': '镜头缓慢推进，雪花飘落'},
        {'type': 'image_url',
         'image_url': {'url': IMG_URL}},
    ],
    'ratio': 'adaptive',
    'duration': 4,
    'resolution': '720p',
}

print("=" * 72)
print("Seedance 2.5 首帧生视频参数测试")
print("=" * 72)
print()
print("输入图: 月白（雪夜院门，白衣女子）")
print()

tasks = []
for label, payload in [
    ("方案A: 顶层字段 + role=first_frame", payload_a),
    ("方案B: text 里带 --参数", payload_b),
    ("方案C: 顶层字段 + 无 role", payload_c),
]:
    tid = submit(label, payload)
    tasks.append((label, tid))
    print()

print("=" * 72)
print("等待所有任务")
print("=" * 72)
print()

results = []
for label, tid in tasks:
    if not tid:
        results.append((label, None))
        continue

    print("-" * 72)
    print(label)
    print("  task:", tid)

    url, d = wait_task(tid)
    if url:
        print("  ✅ 完成")
        print("  URL:", url[:80], '...')
        results.append((label, url, d))
    else:
        err = (d or {}).get('error', '') if d else 'timeout'
        print("  ❌ 失败:", str(err)[:200])
        results.append((label, None, d))
    print()

print("=" * 72)
print("汇总")
print("=" * 72)
for r in results:
    label, url = r[0], r[1]
    print("  %-36s %s" % (label, '✅' if url else '❌'))

# 保存 URL 供下载
import pathlib

pathlib.Path(r'D:\deepseek文件区\manju\_ark_test\urls.json').write_text(
    json.dumps({r[0]: r[1] for r in results if r[1]},
               ensure_ascii=False, indent=2),
    encoding='utf-8')
print()
print("URL 已保存到 _ark_test/urls.json")
