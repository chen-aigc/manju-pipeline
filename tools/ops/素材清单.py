#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""素材清单工具：给「素材仓 / 代码仓」划边界。

背景：素材（图/视频/音频，GB 级）不该进代码仓，但「这一集用了哪些素材、
有没有被换过」必须可追溯。做法：代码仓只存 KB 级清单（路径+大小+指纹），
素材本体放素材仓或对象存储。

用法：
    # 生成/更新某一集的清单（输出到代码仓的 assets_manifest/ 下）
    python tools\\ops\\素材清单.py build --root projects\\断剑月白\\chapter_001 ^
        --out assets_manifest\\断剑月白\\chapter_001.json

    # 对比：素材有没有变（新增/删除/修改）
    python tools\\ops\\素材清单.py diff --old assets_manifest\\...\\chapter_001.json ^
        --root projects\\断剑月白\\chapter_001

    # 只看摘要（文件数 / 总大小 / 重复组）
    python tools\\ops\\素材清单.py summary --manifest assets_manifest\\...\\chapter_001.json
"""
import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from manju.core import manifest as mf  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="素材清单：代码仓只存清单，素材本体在外面")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="扫描目录生成清单")
    b.add_argument("--root", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--python-only", action="store_true", help="不用原生指纹")

    d = sub.add_parser("diff", help="对比当前素材与旧清单")
    d.add_argument("--old", required=True)
    d.add_argument("--root", required=True)

    s = sub.add_parser("summary", help="打印清单摘要")
    s.add_argument("--manifest", required=True)

    args = ap.parse_args()

    if args.cmd == "build":
        summary = mf.manifest_from_dir(args.root, args.out,
                                       prefer_native=not args.python_only)
        print("  ✅ 清单已写: %s" % args.out)
        print("  " + json.dumps(summary, ensure_ascii=False))
        return 0

    if args.cmd == "diff":
        old = mf.read_manifest(args.old)
        if not old:
            print("  ❌ 旧清单不存在或损坏: %s" % args.old)
            return 1
        new = mf.build_manifest(args.root)
        diff = mf.diff_manifest(old, new)
        print("  新增 %d / 删除 %d / 修改 %d / 未变 %d" % (
            len(diff["added"]), len(diff["removed"]),
            len(diff["changed"]), diff["same_count"]))
        for key in ("added", "removed", "changed"):
            for p in diff[key][:10]:
                print("   %-8s %s" % (key, p))
            if len(diff[key]) > 10:
                print("   %-8s ... 还有 %d 个" % (key, len(diff[key]) - 10))
        return 0

    if args.cmd == "summary":
        m = mf.read_manifest(args.manifest)
        if not m:
            print("  ❌ 清单不存在或损坏: %s" % args.manifest)
            return 1
        print("  " + json.dumps(mf.manifest_summary(m), ensure_ascii=False))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
