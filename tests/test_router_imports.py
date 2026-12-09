# -*- coding: utf-8 -*-
"""路由里的相对导入必须能解析到真实模块。

为什么专门测这个：
    2026-12-09 发现 chapters.py 里写了 `from ..tts import probe_duration`，
    但 `manju.web.tts` 并不存在（tts 在 `manju.tts`）—— 正确的写法是三个点 `...tts`。
    这个 ImportError 被 `except Exception: pass` 吞掉，表现为「分辨率/时长永远是 0」，
    界面上看只是两个短横线，很难联想到是导入写错。

测法：扫描 src/manju/web/routers/*.py 里所有 `from ..X import` / `from ...X import`，
用 importlib.util.find_spec 解析目标模块，解析不到就报错并提示正确点数。
"""
import importlib.util
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
ROUTERS = ROOT / "src" / "manju" / "web" / "routers"

# from ..X import / from ...X import（只关心模块路径，不管 import 了啥）
PAT = re.compile(r"^\s*from\s+(\.{1,3})([A-Za-z_][\w.]*)\s+import\b", re.M)


def _resolve(pkg: str, module: str) -> bool:
    """返回 manju.<pkg>.<module> 这类路径是否存在对应模块。"""
    return importlib.util.find_spec(module) is not None


def test_router_relative_imports_resolve():
    docs = []
    for f in sorted(ROUTERS.glob("*.py")):
        text = f.read_text(encoding="utf-8")
        for m in PAT.finditer(text):
            dots, module = m.group(1), m.group(2)
            # 点数决定绝对路径（和 AGENTS.md 的约定一致）：
            #   .  → 同级（routers 里几乎不用）
            #   .. → manju.web.<module>
            #   ...→ manju.<module>
            if dots in (".", ".."):
                target = "manju.web." + module
            else:
                target = "manju." + module
            docs.append((f.name, dots, module, target))

    assert docs, "没扫到任何相对导入，检查正则"

    bad = []
    for fname, dots, module, target in docs:
        try:
            ok = importlib.util.find_spec(target) is not None
        except (ImportError, ModuleNotFoundError, ValueError):
            ok = False
        if not ok:
            bad.append((fname, dots, module, target))

    assert not bad, (
        "以下相对导入解析不到真实模块（ImportError 会被 except 吞掉，表现为功能静默失效）：\n"
        + "\n".join("  %s: from %s%s → %s" % (f, d, m, t) for f, d, m, t in bad)
        + "\n提示：routers 访问 manju 顶层模块用三个点 ...，访问 manju.web.* 用两个点 .."
    )
