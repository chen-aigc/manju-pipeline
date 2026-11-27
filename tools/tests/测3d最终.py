# -*- coding: utf-8 -*-
"""3D / 电台 API 最终端到端测试。"""
import json
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

BASE = "http://127.0.0.1:8501"


def post(path, data, timeout=600):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=30) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]


print("=" * 72)
print("3D / 电台 API 最终测试")
print("=" * 72)
print()

# ================================================================
# 1. 3D 场景列表
# ================================================================
print("1. GET /api/3d/scenes")
st, d = get("/api/3d/scenes")
print("   状态:", st)
print("   available:", d.get("available"))
print("   场景:", [s["name"] for s in (d.get("scenes") or [])])
print("   渲染器:", [(r["name"], r["available"])
                    for r in (d.get("renderers") or [])])
print()

# ================================================================
# 2. 3D 预检
# ================================================================
print("2. POST /api/3d/render (dry_run)")
st, d = post("/api/3d/render", {
    "scene_path": r"D:\deepseek文件区\manju\assets\scenes\test_scene.blend",
    "scene_name": "test_scene",
    "camera": {"fps": 12, "duration_sec": 0.5,
               "keyframes": [{"frame": 0, "location": [5, -5, 3],
                              "rotation": [1.1, 0, 0.79]},
                             {"frame": 6, "location": [4, -6, 3],
                              "rotation": [1.1, 0, 0.6]}]},
    "spec": {"width": 320, "height": 568, "fps": 12, "samples": 8},
    "dry_run": True,
})
print("   状态:", st)
if st == 200:
    print("   帧数:", d.get("frames"))
    print("   分辨率:", d.get("resolution"))
    print("   引擎:", d.get("engine"))
else:
    print("   ", str(d)[:200])
print()

# ================================================================
# 3. 3D 真实渲染
# ================================================================
print("3. POST /api/3d/render (真实渲染，约 30 秒)")
t0 = time.time()
st, d = post("/api/3d/render", {
    "project": "断剑月白", "chapter": 1,
    "out_name": "api_3d_test",
    "scene_path": r"D:\deepseek文件区\manju\assets\scenes\test_scene.blend",
    "scene_name": "test_scene",
    "camera": {"fps": 8, "duration_sec": 0.5,
               "keyframes": [{"frame": 0, "location": [5, -5, 3],
                              "rotation": [1.1, 0, 0.79]},
                             {"frame": 4, "location": [4.5, -5.5, 3],
                              "rotation": [1.1, 0, 0.7]}]},
    "spec": {"width": 320, "height": 568, "fps": 8, "samples": 8,
             "engine": "BLENDER_EEVEE"},
}, timeout=600)
elapsed = time.time() - t0
print("   状态:", st, " 耗时 %.1f 秒" % elapsed)
if st == 200:
    print("   帧数:", d.get("frames"))
    print("   时长:", d.get("duration"), "秒")
    print("   目录:", d.get("frames_dir"))
    print("   引擎:", (d.get("data") or {}).get("engine"))
else:
    print("   ❌", str(d)[:300])
print()

# ================================================================
# 4. 电台预检
# ================================================================
print("4. POST /api/radio/render (dry_run)")
st, d = post("/api/radio/render", {
    "script": {
        "title": "预检",
        "segments": [
            {"kind": "speech", "text": "测试文本一。"},
            {"kind": "silence", "duration": 1.0},
            {"kind": "speech", "text": "测试文本二。"},
        ],
    },
    "dry_run": True,
})
print("   状态:", st)
if st == 200:
    print("   段数:", d.get("segments"))
    print("   预估:", d.get("estimated_duration"), "秒")
else:
    print("   ", str(d)[:200])
print()

# ================================================================
# 5. 电台真实渲染
# ================================================================
print("5. POST /api/radio/render (真实渲染)")
st, d = post("/api/radio/render", {
    "project": "断剑月白", "chapter": 1,
    "out_name": "api_radio_final",
    "script": {
        "title": "最终测试",
        "voice": "zh-CN-XiaoxiaoNeural",
        "segments": [
            {"kind": "speech", "text": "这是第三段测试。"},
            {"kind": "speech", "text": "渲染成功。"},
        ],
    },
})
print("   状态:", st)
if st == 200:
    print("   音频:", d.get("audio"))
    print("   字幕:", d.get("subtitle"))
    print("   时长:", d.get("duration"), "秒")
else:
    print("   ❌", str(d)[:300])

print()
print("=" * 72)
print("测试完成")
print("=" * 72)
