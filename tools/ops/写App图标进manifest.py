# -*- coding: utf-8 -*-
"""把新图标写进 uni-app 的 manifest.json，并小版本 +1。

为什么要写 manifest：
    HBuilderX 的「App 图标配置」最终就是往 manifest 写 app-plus.distribute.icons。
    直接用文件生成再写 manifest，等于绕过 GUI 做同一件事，
    这样即使 HBuilderX 重开也不会丢（图标路径是工程内相对路径）。

改动：
    · 加 icons 段（android 四档：72/96/144/192）
    · versionName 1.1.0 → 1.1.1，versionCode 110 → 111
      （换图标属于小更新；提高 versionCode 才能覆盖安装）
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

MANIFEST = Path(r"D:\HBuilderX\HBuilderX\AssetMonitorUni\manifest.json")

ICONS_BLOCK = '''            "icons" : {
                "android" : {
                    "hdpi" : "unpackage/res/icons/72x72.png",
                    "xhdpi" : "unpackage/res/icons/96x96.png",
                    "xxhdpi" : "unpackage/res/icons/144x144.png",
                    "xxxhdpi" : "unpackage/res/icons/192x192.png"
                }
            },
'''


def main():
    t = MANIFEST.read_text(encoding="utf-8")

    if '"icons"' in t:
        print("  - 已有 icons 段，跳过")
    else:
        anchor = '        "distribute" : {\n'
        if anchor not in t:
            raise SystemExit("distribute 锚点未匹配，请手动检查 manifest")
        t = t.replace(anchor, anchor + ICONS_BLOCK, 1)
        print("  ✅ 写入 icons 段（android 72/96/144/192）")

    old_vn, new_vn = '"versionName" : "1.1.0"', '"versionName" : "1.1.1"'
    old_vc, new_vc = '"versionCode" : "110"', '"versionCode" : "111"'
    if old_vn in t:
        t = t.replace(old_vn, new_vn)
        print("  ✅ versionName → 1.1.1")
    if old_vc in t:
        t = t.replace(old_vc, new_vc)
        print("  ✅ versionCode → 111")

    MANIFEST.write_text(t, encoding="utf-8")

    d = json.loads(MANIFEST.read_text(encoding="utf-8"))
    print("  ── JSON 校验通过")
    print("     版本: %s (%s)" % (d["versionName"], d["versionCode"]))
    print("     图标: %s" % json.dumps(d["app-plus"]["distribute"]["icons"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
