# -*- coding: utf-8 -*-
"""修 line 104：PowerShell 把 $PREV 当变量展开了，写成了 `[ -z "" ]`（恒真 → 永远 exit 1）。

教训：含 `$变量` 的 shell 代码**不要**用 PowerShell 的 @"..."@ here-string，
      PS 会先展开一遍。要么写成脚本文件，要么用单引号 here-string @'...'@。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DEPLOY = Path(r"D:\deepseek文件区\github-it-monitor\deploy.sh")

BAD = 'if [ -z "" ]; then red "[错误] 没有可回滚的备份"; exit 1; fi'
GOOD = 'if [ -z "$PREV" ]; then red "[错误] 没有可回滚的备份"; exit 1; fi'


def main():
    t = DEPLOY.read_text(encoding="utf-8")
    if BAD not in t:
        print("  - 没有发现问题行（可能已是正确的）")
        return 0
    DEPLOY.write_text(t.replace(BAD, GOOD, 1), encoding="utf-8")
    print("  ✅ 已修回 $PREV")
    for i, l in enumerate(DEPLOY.read_text(encoding='utf-8').split("\n"), 1):
        if "没有可回滚的备份" in l:
            print("  %d: %s" % (i, l.strip()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
