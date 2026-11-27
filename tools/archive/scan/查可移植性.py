# -*- coding: utf-8 -*-
"""可移植性静态检查：不执行安装，只看代码和配置。"""
import os
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')

print("=" * 74)
print("可移植性静态检查")
print("=" * 74)
print()

# ================================================================
# 1. 源码里的绝对路径
# ================================================================
print("[1] 源码里的绝对路径")
hits = []
pat = re.compile(r'["\']([A-Za-z]:[\\/][^"\']*)["\']')
for f in (BASE / "src").rglob("*.py"):
    try:
        text = f.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        continue
    for i, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("#"):
            continue
        for m in pat.finditer(line):
            hits.append((f.relative_to(BASE), i, m.group(1)[:80],
                         line.strip()[:80]))

if hits:
    for rel, ln, path, src in hits[:20]:
        print("  %s:%d" % (rel, ln))
        print("    路径: %s" % path)
        print("    %s" % src[:70])
    if len(hits) > 20:
        print("  ... 共 %d 处" % len(hits))
else:
    print("  ✅ 没有硬编码绝对路径")
print()

# ================================================================
# 2. 脚本层（tools/ 和根目录）
# ================================================================
print("[2] 脚本层（不影响主程序）")
script_hits = 0
for f in list((BASE / "tools").glob("*.py")) + list(BASE.glob("*.py")):
    try:
        text = f.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        continue
    n = len(pat.findall(text))
    if n:
        script_hits += n
print("  tools/ 和根目录脚本里共 %d 处（这些是我的一次性工具，不影响运行）"
      % script_hits)
print()

# ================================================================
# 3. .env 里的绝对路径
# ================================================================
print("[3] .env 里的绝对路径")
env = BASE / ".env"
if env.exists():
    for line in env.read_text(encoding="utf-8").split("\n"):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if re.search(r"[A-Za-z]:[\\/]", s):
            print("  ⚠️", s[:110])
print()

# ================================================================
# 4. 依赖清单
# ================================================================
print("[4] 依赖清单")
missing = []
for name in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile"):
    p = BASE / name
    ok = p.exists()
    print("  %s %s" % ("✅" if ok else "❌", name))
    if not ok:
        missing.append(name)
if len(missing) == 4:
    print("  → 全部缺失，新机器上要 pip install 一堆包")
print()

# ================================================================
# 5. 已装依赖数量
# ================================================================
print("[5] 已装的第三方包")
import subprocess
try:
    r = subprocess.run(
        [sys.executable, "-m", "pip", "list", "--format=freeze"],
        capture_output=True, text=True, timeout=60)
    pkgs = [l for l in r.stdout.split("\n") if "==" in l]
    print("  共 %d 个包" % len(pkgs))
    # 关键依赖
    KEY = ["fastapi", "uvicorn", "httpx", "pillow", "openpyxl",
           "edge-tts", "python-docx", "faster-whisper", "numpy"]
    for k in KEY:
        found = [p for p in pkgs if p.lower().startswith(k + "==")]
        if found:
            print("    %-18s %s" % (k, found[0].split("==")[1]))
except Exception as exc:  # noqa: BLE001
    print("  获取失败:", exc)
print()

# ================================================================
# 6. 外部工具依赖
# ================================================================
print("[6] 外部工具（PATH 里）")
import shutil
for exe in ("ffmpeg", "ffprobe"):
    p = shutil.which(exe)
    print("  %s %-10s %s" % ("✅" if p else "❌", exe,
                            (p or "")[:60]))
print("  ⚠️ blender  需要单独装或拷贝便携版")
print()

# ================================================================
# 7. 目录
# ================================================================
print("[7] 目录结构")
for d in ("src", "projects", "assets", ".venv"):
    p = BASE / d
    if p.exists():
        sz = sum(f.stat().st_size for f in p.rglob("*")
                 if f.is_file()) / 1e6
        n = len([f for f in p.rglob("*") if f.is_file()])
        print("  ✅ %-10s %d 个文件  %.0f MB" % (d, n, sz))
    else:
        print("  ❌ %-10s 缺失" % d)
print()

# ================================================================
# 8. config.py 怎么找路径
# ================================================================
print("[8] config.py 的路径策略")
cfg = (BASE / "src" / "manju" / "config.py")
if cfg.exists():
    text = cfg.read_text(encoding="utf-8")
    for line in text.split("\n")[:80]:
        s = line.strip()
        if any(k in s for k in ("ROOT", "PROJECTS_DIR", "ASSETS_DIR",
                                "__file__", "Path")):
            print("  ", s[:90])
print()
