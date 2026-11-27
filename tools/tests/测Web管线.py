# -*- coding: utf-8 -*-
"""通过 Web API 提交一个 1 镜的测试任务，验证管线。"""
import json
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

BASE = 'http://127.0.0.1:8501'


def post(path, data):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data, ensure_ascii=False).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:500]
        return e.code, body
    except Exception as e:
        return 0, repr(e)


def get(path):
    req = urllib.request.Request(BASE + path, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]
    except Exception as e:
        return 0, repr(e)


print("=" * 70)
print("Web 管线测试")
print("=" * 70)
print()

# 1. 查看现有项目
st, projects = get('/api/projects')
print("[1] 项目列表: %s" % st)
if isinstance(projects, dict):
    items = projects.get('projects') or projects.get('items') or []
    print("  共 %d 个" % len(items))
    for p in items[:5]:
        print("  -", p.get('name'))
print()

# 2. 提交测试任务
print("[2] 提交 1 镜测试任务...")

payload = {
    'series': '_测试_管线验证',
    'chapter': 1,
    'shots': 1,
    'story': '雪夜，一个满身血污的年轻男人站在院门外，'
             '门里透出暖黄灯光。',
    'providers': {
        'image': 'doubao',
        'video': 'jimeng',
        'tts': 'ark',
    },
}

st, resp = post('/api/jobs', payload)
print("  状态: %s" % st)

if isinstance(resp, dict):
    job_id = resp.get('id') or resp.get('job_id')
    print("  ✅ 任务已提交: %s" % job_id)
else:
    print("  ❌ %s" % str(resp)[:300])
    sys.exit(1)

print()

# 3. 轮询进度
print("[3] 轮询进度...")
for i in range(120):
    time.sleep(5)
    st, job = get('/api/jobs/%s' % job_id)

    if not isinstance(job, dict):
        print("  查询失败:", str(job)[:100])
        continue

    status = job.get('status', '?')
    progress = job.get('progress', 0)
    stage = job.get('stage', '')

    print("  [%3d 秒] %-10s %5.1f%%  %s"
          % ((i + 1) * 5, status, progress * 100, stage))

    if status in ('done', 'failed', 'cancelled'):
        print()
        print("最终状态:", status)
        if status == 'failed':
            print("错误:", job.get('error', ''))
        break
