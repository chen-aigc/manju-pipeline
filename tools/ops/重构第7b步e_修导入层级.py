# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""收尾修 2：helpers.py 里的函数缺少 config 导入 + misc 的相对导入层级。

两个具体错误：
    1) helpers.py 的 key_status() 用了 config，但 helpers.py 顶部没有
       `from ... import config`（函数是从 server.py 搬来的，那里有）。
       → 报 NameError: name 'config' is not defined（settings 接口 500）。

    2) misc.py 里 health_fix 用了 `from ..setup_check import run_setup`，
       但这行是从 server.py 视角写的（server.py 在 web/ 下，..setup_check = manju.setup_check）；
       到了 routers/ 就成了 manju.web.setup_check，不存在。
       → 修成 `from ...setup_check import run_setup`。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_refactor")
HELPERS = R / "src/manju/web/helpers.py"
ROUTERS = R / "src/manju/web/routers"


def main():
    # ---------- 1) helpers.py 补 config ----------
    ht = HELPERS.read_text(encoding="utf-8")
    if "from ... import config" not in ht:
        ht = ht.replace("import json\nfrom pathlib import Path",
                        "import json\nfrom pathlib import Path\n\nfrom ... import config", 1)
        HELPERS.write_text(ht, encoding="utf-8")
        print("  ✅ helpers.py 补 `from ... import config`")
    else:
        print("  helpers.py 已有 config")

    # ---------- 2) routers 里所有 ..xxx 不该指向 web 内部模块的，改三点 ----------
    # 这些模块都在 manju 下（不是 manju.web 下）
    top_level = ["core", "plugins", "setup_check", "config", "versioning",
                 "providers", "assets", "integrations"]
    fixed_total = 0
    for p in sorted(ROUTERS.glob("*.py")):
        t = p.read_text(encoding="utf-8")
        orig = t
        for mod in top_level:
            t = t.replace("from ..%s import" % mod, "from ...%s import" % mod)
            t = t.replace("from ..%s." % mod, "from ...%s." % mod)
        if t != orig:
            p.write_text(t, encoding="utf-8")
            n = sum(1 for a, b in zip(orig.split("\n"), t.split("\n")) if a != b)
            print("  ✅ %-14s 修 %d 行导入层级" % (p.name, n))
            fixed_total += n
    print("  共修 %d 行" % fixed_total)

    # ---------- 3) 回读校验 ----------
    print()
    for p in sorted(ROUTERS.glob("*.py")):
        t = p.read_text(encoding="utf-8")
        bad = re.findall(r"^from \.\.[a-z_]+", t, re.M)
        if bad:
            print("  ⚠️ %-14s 仍有: %s" % (p.name, sorted(set(bad))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
