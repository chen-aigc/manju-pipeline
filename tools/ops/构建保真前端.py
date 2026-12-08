# -*- coding: utf-8 -*-
"""构建「保真 Vue 版」并部署到后端静态目录。

为什么要这个脚本：
    web-vue-legacy/ 是独立工程，构建产物在它自己的 dist-legacy/ 下；
    后端要能访问，必须落到 src/manju/web/static/vue-legacy/。
    以前是手工复制（容易忘、容易复制到一半），现在一条命令：
        python tools/ops/构建保真前端.py

回退：
    首页由 media.py 决定。设 MANJU_WEB_ENTRY=legacy 重启服务即回旧前端；
    或者直接删掉 static/vue-legacy/index.html，首页会自动退到 app/ 或 legacy/。
"""
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
SRC = ROOT / "web-vue-legacy"
DST = ROOT / "src" / "manju" / "web" / "static" / "vue-legacy"
NPM = "npm.cmd" if sys.platform.startswith("win") else "npm"


def main() -> int:
    """跑 npm build，再把 dist-legacy 同步到 static/vue-legacy。"""
    if not (SRC / "package.json").exists():
        print("  ❌ 找不到 web-vue-legacy/package.json")
        return 1

    print("  [1/2] npm run build …")
    r = subprocess.run([NPM, "run", "build"], cwd=str(SRC),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", shell=False)
    if r.returncode != 0:
        print("  ❌ 构建失败")
        print((r.stdout or "")[-1500:])
        print((r.stderr or "")[-1500:])
        return r.returncode

    dist = SRC / "dist-legacy"
    if not (dist / "index.html").exists():
        print("  ❌ 构建产物里没有 index.html")
        return 1

    print("  [2/2] 同步到 static/vue-legacy …")
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(dist, DST)

    index = DST / "index.html"
    print("  ✅ 完成：%s（%.1f KB）" % (index, index.stat().st_size / 1024))
    print("     访问：http://127.0.0.1:8501/  （默认入口，见 media.py 的 MANJU_WEB_ENTRY）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
