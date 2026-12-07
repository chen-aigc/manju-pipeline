# -*- coding: utf-8 -*-
"""修告警兜底的三个问题（单测抓出两个 + 一个导入缺失）。

1. `Path` 没导入 → 落盘路径一崩，整个告警函数抛 NameError
2. `_post_webhook_with_retry` 成功返回 bool、失败返回 tuple
   → 调用方只判断 `if ok:` 时，失败元组 (False, err) 是真值 → 误判成发送成功
   修法：统一返回 (bool, err)，调用方解包
3. 落盘文件要纳入 .gitignore（运行时产物，不该入库）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")
GI = Path(r"D:\deepseek文件区\github-it-monitor\.gitignore")


def patch_text(text, old, new, label, count=1):
    if text.count(old) != count:
        print("  ⚠️ 锚点不匹配（%s）：出现 %d 次" % (label, text.count(old)))
        return text
    print("  ✅ %s" % label)
    return text.replace(old, new, count)


def main():
    t = APP.read_text(encoding="utf-8")

    # 1) 补 from pathlib import Path
    if "from pathlib import Path" not in t:
        t = patch_text(t, "import time\n", "import time\nfrom pathlib import Path\n",
                       "补 from pathlib import Path")

    # 2) 统一返回 (bool, err)
    t = patch_text(
        t,
        '''        ok, err = _post_webhook_once(url, text)
        if ok:
            if attempt:
                metric_add("alerts_retried_total")
                log.info("告警第 %d 次重试成功", attempt)
            return True
        last_err = err''',
        '''        ok, err = _post_webhook_once(url, text)
        if ok:
            if attempt:
                metric_add("alerts_retried_total")
                log.info("告警第 %d 次重试成功", attempt)
            return True, ""
        last_err = err''',
        "重试成功返回 (True, \"\")")

    # 3) 调用方解包
    t = patch_text(
        t,
        '''    if WEBHOOK_URL:
        ok = _post_webhook_with_retry(WEBHOOK_URL, text)
        if ok:''',
        '''    if WEBHOOK_URL:
        ok, _err = _post_webhook_with_retry(WEBHOOK_URL, text)
        if ok:''',
        "调用方解包 (ok, err)")

    APP.write_text(t, encoding="utf-8")

    # 4) .gitignore 加运行产物
    gi = GI.read_text(encoding="utf-8")
    if "alerts_backlog" not in gi:
        gi = gi.rstrip("\n") + "\n\n# 告警落盘队列（运行时产物）\nalerts_backlog.jsonl\n"
        GI.write_text(gi, encoding="utf-8")
        print("  ✅ .gitignore 加了 alerts_backlog.jsonl")

    print("     app.py %d 行" % len(APP.read_text(encoding='utf-8').split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
