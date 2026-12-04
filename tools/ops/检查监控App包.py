# -*- coding: utf-8 -*-
"""检查新打的 APK：运行时版本 / APPID / 资源包是否完整。

为什么用脚本而不是命令行内联：
    PowerShell here-string 会把正则里的引号和 $ 吃掉，
    内联写法已经踩过两次（SyntaxError: '(' was never closed）。
"""
import re
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APK = Path(r"D:\HBuilderX\HBuilderX\HotelMonitorAPP\unpackage\release\apk"
           r"\H5CC0EFC9__20261204180429.apk")

OLD_RUNTIME = "1.9.9.82692"   # 旧包的运行时


def main():
    if not APK.exists():
        print("  ❌ APK 不存在: %s" % APK)
        return 1

    size_mb = APK.stat().st_size / 1024 / 1024
    print("  APK: %s" % APK.name)
    print("  大小: %.2f MB   时间: %s" % (size_mb, APK.stat().st_mtime))

    z = zipfile.ZipFile(APK)

    # 1) 运行时版本与 APPID
    ctl = z.read("assets/data/dcloud_control.xml").decode("utf-8", "replace")
    ver = re.search(r'version="([^"]+)"', ctl)
    appid = re.search(r'appid="([^"]+)"', ctl)
    ver_s = ver.group(1) if ver else "未知"
    appid_s = appid.group(1) if appid else "未知"

    print()
    print("  === 关键配置 ===")
    print("  5+App 运行时版本 : %s" % ver_s)
    print("  APK 内 APPID     : %s" % appid_s)
    print("  旧包运行时        : %s" % OLD_RUNTIME)
    print("  运行时是否升级    : %s"
          % ("✅ 是（已换新引擎）" if ver_s != OLD_RUNTIME else "❌ 还是老引擎"))
    print("  APPID 是否为新绑 : %s"
          % ("✅ H5CC0EFC9" if appid_s == "H5CC0EFC9" else "⚠️ %s" % appid_s))

    # 2) 资源包
    www = [n for n in z.namelist() if re.search(r"assets/apps/[^/]+/www/index\.html$", n)]
    print()
    print("  === 资源包 ===")
    print("  www/index.html 条目: %d 个" % len(www))
    for w in www:
        print("    %s" % w)

    # 3) 本地 index.html 里的跳转地址
    if www:
        html = z.read(www[0]).decode("utf-8", "replace")
        m = re.search(r"location\.replace\(\s*['\"]([^'\"]+)['\"]", html)
        print("  本地页跳转地址: %s" % (m.group(1) if m else "（未找到 replace）"))

    # 4) lib 架构
    libs = sorted({n.split("/")[1] for n in z.namelist()
                   if n.startswith("lib/") and n.count("/") >= 2})
    print()
    print("  === 其他 ===")
    print("  so 架构: %s" % (libs or "无"))
    print("  文件条目数: %d" % len(z.namelist()))

    # 5) 文件哈希（便于装机后核对）
    import hashlib
    h = hashlib.sha256(APK.read_bytes()).hexdigest()
    print("  SHA256: %s" % h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
