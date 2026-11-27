# -*- coding: utf-8 -*-
"""归档 tools/：按用途分目录，加 README。

现状：415 个 .py 平铺在一个目录里，分不清哪些还在用、哪些是一次性补救。
面试官看到会问「这些是什么」。

归档后：
    tools/
    ├── 一键回归.py          入口，留根目录
    ├── README.md            ← 新加
    ├── ops/                 常驻运维工具（回归依赖 + 日常用的）
    ├── tests/               测试脚本
    └── archive/             一次性脚本
        ├── sd15/            28 个 SD 出图实验（互相 import，整组不动）
        └── ...              其余按用途分

关键约束：
    · 一键回归.py 里写死了 tools/检查前端import.py、tools/安全测试.py
    · SD15 那 28 个互相 import，必须整组移动，否则 import 断
"""
import re
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
TOOLS = ROOT / "tools"

# ---------- 1. 白名单：这些留在 tools/ 或 ops/ ----------
# 回归入口本身留根目录
KEEP_ROOT = {"一键回归.py", "分析tools.py", "归档tools.py"}

# 常驻工具 → ops/
OPS = {
    "安全测试.py",          # 被一键回归调用
    "检查前端import.py",     # 被一键回归调用
    "测熔断器.py",
    "测熔断集成.py",
    "测并发写.py",
    "测多机上报.py",
    "测连点.py",
    "测上报防线.py",
    "验账本合并.py",
    "清理测试残留.py",
    "手册转docx.py",
    "扫前端字段类型.py",
    "扫并发风险.py",
    "查账本维度.py",
    "查字段匹配.py",
}

# SD15 实验组：28 个互相 import，整组移
SD15 = {
    "2.5D对比", "2.5D精修", "LoRA场景测试", "LoRA权重点验", "SD15完整管线",
    "SD15跑40镜", "V3中式", "V3对比", "低权重风格", "双人区域IPAdapter",
    "国风厚涂", "图生图", "图生图_裁脸", "完整场景测试", "提示词压缩",
    "新库跑10镜", "最终对比", "林越v2", "林越重做", "水墨国风",
    "灯笼修正", "生成动作帧", "短提示词8镜", "重做角色库v3", "重生成素材",
    "雪夜入门素材", "风格对比", "风格迁移",
}

# ---------- 2. 分类函数 ----------
def target_for(stem: str) -> str:
    """返回相对 tools/ 的目标子目录（不含文件名）。"""
    name = stem + ".py"
    if name in KEEP_ROOT:
        return ""
    if name in OPS:
        return "ops"
    if stem in SD15:
        return "archive/sd15"

    # 测试脚本（名字以 测 开头，且不是 ops 里的）
    if stem.startswith("测") or stem.lower().startswith("test"):
        return "tests"

    # 其余按名字前缀归档
    if stem.startswith("修") or stem.startswith("clean") or stem.startswith("fix"):
        return "archive/fix"
    if stem.startswith("扫") or stem.startswith("查"):
        return "archive/scan"
    if stem.startswith("加") or stem.startswith("add"):
        return "archive/add"
    if stem.startswith("改") or stem.startswith("转") or stem.startswith("接入") \
            or stem.startswith("合并"):
        return "archive/refactor"
    if stem.startswith("补"):
        return "archive/fill"
    return "archive/misc"


# ---------- 3. 执行移动 ----------
print("=" * 70)
print("归档 tools/")
print("=" * 70)

files = sorted(TOOLS.glob("*.py"))
plan = {}
for f in files:
    d = target_for(f.stem)
    plan.setdefault(d, []).append(f)

moved = 0
for d in sorted(plan):
    items = plan[d]
    label = d or "(根目录)"
    print("  %-22s %3d 个" % (label, len(items)))
    if not d:
        continue
    dest_dir = TOOLS / d
    dest_dir.mkdir(parents=True, exist_ok=True)
    for f in items:
        dest = dest_dir / f.name
        try:
            f.replace(dest)
            moved += 1
        except Exception as exc:  # noqa: BLE001
            print("     ❌ %s: %r" % (f.name, exc))

print()
print("  移动了 %d 个文件" % moved)

# ---------- 4. 改 一键回归.py 里的路径 ----------
print()
print("=" * 70)
print("修正路径引用")
print("=" * 70)
reg = TOOLS / "一键回归.py"
if reg.exists():
    t = reg.read_text(encoding="utf-8")
    before = t
    t = t.replace("tools/检查前端import.py", "tools/ops/检查前端import.py")
    t = t.replace("tools/安全测试.py", "tools/ops/安全测试.py")
    if t != before:
        reg.write_text(t, encoding="utf-8")
        print("  ✅ 一键回归.py 里的路径已更新")
    else:
        print("  ⏭ 没有需要改的路径")
else:
    print("  ⚠️ 找不到 一键回归.py")

# ---------- 5. 检查还有没有硬编码的 tools/xxx.py ----------
print()
print("=" * 70)
print("检查残留的硬编码路径")
print("=" * 70)
leftovers = []
for f in TOOLS.rglob("*.py"):
    t = f.read_text(encoding="utf-8", errors="replace")
    if "__pycache__" in str(f):
        continue
    for m in re.finditer(r"tools/([^\"'\s\)]+\.py)", t):
        target = m.group(1)
        if "/" in target:
            continue
        cand = TOOLS / target
        if not cand.exists():
            leftovers.append((f.name, target))
if leftovers:
    for src, tgt in leftovers[:20]:
        print("  %-32s → tools/%s  (找不到)" % (src, tgt))
    print("  共 %d 处" % len(leftovers))
else:
    print("  ✅ 没有失效的路径引用")
