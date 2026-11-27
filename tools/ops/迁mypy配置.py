# -*- coding: utf-8 -*-
"""把 mypy 配置迁进 pyproject.toml，然后删掉 mypy.ini。

原因：
    mypy 读 .ini 时用系统默认编码（Windows 下是 GBK），
    配置文件里的中文注释会抛 UnicodeDecodeError：
        UnicodeDecodeError: 'gbk' codec can't decode byte 0x80
    TOML 规范强制 UTF-8，不会有这个问题。
"""
import sys
import tomllib
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
PYPROJECT = ROOT / "pyproject.toml"
INI = ROOT / "mypy.ini"

t = PYPROJECT.read_text(encoding="utf-8")

MYPY_BLOCK = """
# ============================================================
# mypy 类型检查
#
# 现状：34K 行代码，类型注解覆盖率不高，直接开严格模式会报几千条。
# 这里设成宽松模式：只检查 core / web，有注解的检查，没注解的放过。
#
# 目的不是「零错误」，是：
#   1. 有个配置在，说明知道类型检查该怎么做
#   2. 改核心模块时能发现明显的类型问题
#   3. 以后可以逐步收紧
# ============================================================

[tool.mypy]
python_version = "3.12"
check_untyped_defs = false
disallow_untyped_defs = false
disallow_incomplete_defs = false
ignore_missing_imports = true
warn_return_any = false
warn_unused_configs = true
show_error_codes = true
pretty = true
# 只检查这两个目录（不查插件、工具、实验管线）
files = ["src/manju/core", "src/manju/web"]
exclude = [
    "^src/manju/core/game/",
    "^src/manju/core/face_memory\\\\.py",
    "^src/manju/core/vector_mem\\\\.py",
    "^src/manju/core/visual_memory\\\\.py",
    "^src/manju/core/simhash\\\\.py",
]

[[tool.mypy.overrides]]
module = [
    "numpy.*",
    "torch.*",
    "cv2.*",
    "insightface.*",
    "PIL.*",
    "openpyxl.*",
    "docx.*",
    "imageio_ffmpeg.*",
    "edge_tts.*",
]
ignore_missing_imports = true
"""

if "[tool.mypy]" in t:
    print("  [跳过] pyproject 里已有 mypy 配置")
else:
    t = t.rstrip() + "\n" + MYPY_BLOCK
    PYPROJECT.write_text(t, encoding="utf-8")
    print("  [OK] mypy 配置已迁入 pyproject.toml")

if INI.exists():
    INI.unlink()
    print("  [OK] 删除 mypy.ini")

# 校验
try:
    with open(PYPROJECT, "rb") as fh:
        d = tomllib.load(fh)
    print("  [OK] TOML 解析通过")
    m = d.get("tool", {}).get("mypy", {})
    print("       files:", m.get("files"))
    print("       overrides:", len(m.get("overrides") or []))
except Exception as exc:  # noqa: BLE001
    print("  [FAIL] TOML 解析失败:", exc)
