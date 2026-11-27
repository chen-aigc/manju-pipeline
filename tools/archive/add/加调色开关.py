# -*- coding: utf-8 -*-
"""把「电影调色」做成可选配置。

背景：
    成片阶段会给整集套一层电影调色（S 曲线 + 冷暖分离 + 暗角 + 锐化 + 颗粒）。
    效果是有的，但要跑 curves/noise 这套滤镜，实测 40 镜 1080p 要 107 秒
    —— 而且这段时间里 CPU 全程跑满。

    对竖屏短视频来说，颗粒和暗角未必需要，所以做成可选：
        GRADE_STRENGTH = 0    不调色，直接过（快 100 秒）
        GRADE_STRENGTH = 0.5  轻度
        GRADE_STRENGTH = 1.0  标准（默认）
        GRADE_STRENGTH = 1.5  强烈
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

n = 0


def rep(path, old, new, label):
    global n
    p = Path(path)
    t = p.read_text(encoding="utf-8")
    if old not in t:
        print("  ❌ %s" % label)
        return False
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    n += 1
    print("  ✅ %s" % label)
    return True


# ---------- 1. 加进 EDITABLE ----------
rep(r"D:\deepseek文件区\manju\src\manju\web\server.py",
    '''    "EDIT_EXPORT_PACK", "PROJECT_DISK_MAX_MB",
    # 画风
    "IMAGE_STYLE_SUFFIX",''',
    '''    "EDIT_EXPORT_PACK", "PROJECT_DISK_MAX_MB",
    # 画风
    "IMAGE_STYLE_SUFFIX",
    # 电影调色强度：0 = 不调色（成片阶段能省 100 秒）
    "GRADE_STRENGTH",''',
    "GRADE_STRENGTH 加进 EDITABLE")

# ---------- 2. config 里的注释补上说明 ----------
CFG = r"D:\deepseek文件区\manju\src\manju\config.py"
ct = Path(CFG).read_text(encoding="utf-8")
if "GRADE_STRENGTH = 1.0" in ct and "0 = 不调色" not in ct:
    rep(CFG,
        "GRADE_STRENGTH = 1.0                 # 电影调色强度",
        '''# 电影调色强度。0 = 完全不调色（成片阶段能省 100 秒左右），
# 0.5 = 轻、1.0 = 标准、1.5 = 强烈。可在「设置」页里改。
GRADE_STRENGTH = 1.0''',
        "config 补注释")
else:
    print("  ⏭ config 已改过或没有该字段")

print()
print("共改 %d 处" % n)

# 验证
import py_compile
for f in (r"D:\deepseek文件区\manju\src\manju\web\server.py",
          r"D:\deepseek文件区\manju\src\manju\config.py"):
    try:
        py_compile.compile(f, doraise=True)
        print("  ✅ 编译通过:", Path(f).name)
    except Exception as exc:  # noqa: BLE001
        print("  ❌ 编译失败:", f, exc)
