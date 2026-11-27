# -*- coding: utf-8 -*-
"""测试 JsonStore 的跨进程同步。"""
import json
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju.core.store import JsonStore

tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "test.json")

print("=" * 70)
print("JsonStore 跨进程同步测试")
print("=" * 70)
print()

# 1. 基本读写
print("1. 基本读写")
s = JsonStore(path, default={"a": 1})
print("   初始:", s.load())
s.load()["b"] = 2
s.save()
print("   写入后:", json.load(open(path, encoding="utf-8")))
print()

# 2. 外部修改检测
print("2. 外部修改检测")
# 模拟另一个进程写入
with open(path, "w", encoding="utf-8") as f:
    json.dump({"a": 1, "b": 2, "external": "来自另一个进程"}, f)
print("   外部写入后，本进程 load():")
print("   ", s.load())
ok = s.load().get("external") == "来自另一个进程"
print("   检测到外部改动:", "✅" if ok else "❌")
print()

# 3. update 原子操作
print("3. update 原子读-改-写")
def add_counter(data):
    data["counter"] = (data.get("counter") or 0) + 1
    return data
for _ in range(3):
    s.update(add_counter)
print("   counter 值:", s.load().get("counter"), "(应为 3)")
print()

# 4. 损坏文件恢复
print("4. 损坏文件恢复")
with open(path, "w", encoding="utf-8") as f:
    f.write("{ 这不是合法JSON ")
d = s.load()
print("   损坏后 load():", d)
print("   是否返回默认值:", "✅" if isinstance(d, dict) else "❌")
# 检查备份
bak_files = [f for f in os.listdir(tmp) if "corrupt" in f]
print("   备份文件:", bak_files if bak_files else "（无）")
print()

# 5. 真实多进程测试
print("5. 真实多进程同步")
path2 = os.path.join(tmp, "multi.json")
JsonStore(path2, default={"count": 0}).save({"count": 0})

worker_code = r'''
import sys
sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core.store import JsonStore
p = sys.argv[1]
n = int(sys.argv[2])
s = JsonStore(p, default={"count": 0})
for _ in range(n):
    def inc(d):
        d["count"] = (d.get("count") or 0) + 1
        return d
    s.update(inc)
print(s.load().get("count"))
'''

results = []
procs = []
for i in range(4):
    p = subprocess.Popen(
        [sys.executable, "-c", worker_code, path2, "25"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8")
    procs.append(p)

for p in procs:
    out, err = p.communicate(timeout=60)
    if err:
        print("   worker stderr:", err[:200])
    results.append(out.strip())

final = JsonStore(path2, default={}).load().get("count")
print("   4 个进程各加 25 次")
print("   期望: 100")
print("   实际:", final, "✅" if final == 100 else "❌ 有丢失更新")
print()

# 6. mtime 精度测试
print("6. 快速连续写入（mtime 可能相同）")
path3 = os.path.join(tmp, "fast.json")
s3 = JsonStore(path3, default={"v": 0})
for i in range(100):
    s3.load()["v"] = i
    s3.save()
print("   100 次快速写入后 v =", s3.load().get("v"), "(应为 99)")
print()

print("=" * 70)
print("测试完成")
print("=" * 70)
