# -*- coding: utf-8 -*-
"""测试 providers 参数 + 清理测试项目。"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

BASE = "http://127.0.0.1:8501"


def post(path, data):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=15) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


print("=" * 66)
print("providers 端到端测试")
print("=" * 66)
print()

# 1. 带 providers 创建
st, d = post("/api/jobs", {
    "project": "EngineTest2", "chapter": 1, "target_shots": 2,
    "providers": {"image": "doubao", "video": "kling", "tts": "edge"},
})
if st == 200:
    jid = d["id"]
    print("1. ✅ 任务已创建: %s" % jid)
    print("   providers 回显: %s"
          % json.dumps(d.get("providers"), ensure_ascii=False))
else:
    print("1. ❌", st, str(d)[:200])
    jid = None

# 2. 查任务详情，确认 providers 持久化
if jid:
    time.sleep(1)
    st, d = get("/api/jobs/%s" % jid)
    if st == 200:
        print()
        print("2. 任务详情里的 providers: %s"
              % json.dumps(d.get("providers"), ensure_ascii=False))
        ok = d.get("providers") == {"image": "doubao", "video": "kling",
                                    "tts": "edge"}
        print("   持久化正确: %s" % ("✅" if ok else "❌"))

# 3. 等任务结束（会失败，因为项目空）
print()
print("3. 等待任务结束...")
for _ in range(20):
    time.sleep(2)
    st, d = get("/api/jobs/%s" % jid) if jid else (0, {})
    if isinstance(d, dict) and d.get("status") in (
            "done", "failed", "cancelled", "stale"):
        print("   最终状态: %s" % d.get("status"))
        break
else:
    print("   超时")

# 4. 清理
print()
print("4. 清理测试项目")
from manju.core.trash import trash

p = Path(r"D:\deepseek文件区\manju\projects")
targets = [x for x in p.iterdir()
           if x.is_dir() and x.name.startswith("EngineTest")]
if targets:
    tid = trash.move(targets, op="cleanup", user="cli")
    print("   ✅ 已清理 %d 个: %s" % (len(targets), tid))
else:
    print("   没有 EngineTest 项目")

# 5. 最终项目列表
print()
print("5. 剩余项目:")
for x in sorted(p.iterdir()):
    if x.is_dir() and not x.name.startswith('_'):
        sz = sum(f.stat().st_size for f in x.rglob('*') if f.is_file())
        print("   %-24s %6.1f MB" % (x.name, sz / 1024 / 1024))
