# -*- coding: utf-8 -*-
"""测试 3D / 电台的 Web API 端到端。"""
import json
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

BASE = "http://127.0.0.1:8501"


def post(path, data):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=30) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]


print("=" * 70)
print("3D / 电台 API 端到端测试")
print("=" * 70)
print()

# 1. 3D dry_run
print("1. 3D 渲染预检（dry_run）")
st, d = post("/api/3d/render", {
    "scene_path": r"D:\deepseek文件区\manju\assets\scenes\test.blend",
    "scene_name": "test",
    "camera": {"fps": 24, "duration_sec": 3,
               "keyframes": [{"frame": 0, "location": [0, -5, 3],
                              "rotation": [70, 0, 0]}]},
    "spec": {"width": 540, "height": 960, "fps": 24},
    "dry_run": True,
})
print("  状态:", st)
if st == 200:
    print("  场景:", d.get("scene"))
    print("  帧数:", d.get("frames"))
    print("  分辨率:", d.get("resolution"))
else:
    print("  ", str(d)[:150])

# 2. 电台 dry_run
print()
print("2. 电台渲染预检（dry_run）")
st, d = post("/api/radio/render", {
    "script": {
        "title": "测试节目",
        "segments": [
            {"kind": "speech", "text": "第一句"},
            {"kind": "silence", "duration": 1.0},
            {"kind": "speech", "text": "第二句"},
        ],
    },
    "dry_run": True,
})
print("  状态:", st)
if st == 200:
    print("  标题:", d.get("title"))
    print("  段数:", d.get("segments"))
    print("  预估时长:", d.get("estimated_duration"), "秒")
else:
    print("  ", str(d)[:150])

# 3. 3D 真实渲染（placeholder 会失败，因为 scene_path 不存在）
print()
print("3. 3D 真实渲染（预期失败：场景文件不存在）")
st, d = post("/api/3d/render", {
    "project": "断剑月白", "chapter": 1,
    "scene_path": r"D:\不存在的场景.blend",
    "camera": {"duration_sec": 1, "fps": 12},
    "spec": {"width": 320, "height": 568},
})
print("  状态:", st, "(预期 400)")
print("  ", str(d)[:120])

# 4. 电台真实渲染
print()
print("4. 电台真实渲染")
st, d = post("/api/radio/render", {
    "project": "断剑月白", "chapter": 1,
    "out_name": "api_test",
    "script": {
        "title": "API 测试电台",
        "voice": "zh-CN-XiaoxiaoNeural",
        "segments": [
            {"kind": "speech", "text": "这是通过接口渲染的电台。"},
            {"kind": "silence", "duration": 0.3},
            {"kind": "speech", "text": "测试完成。"},
        ],
    },
})
print("  状态:", st)
if st == 200:
    print("  音频:", d.get("audio"))
    print("  字幕:", d.get("subtitle"))
    print("  时长:", d.get("duration"), "秒")
    print("  段信息:", len(d.get("segments") or []), "条")
else:
    print("  ❌", str(d)[:200])

print()
print("=" * 70)
