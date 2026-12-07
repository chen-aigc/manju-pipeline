# -*- coding: utf-8 -*-
"""修 self_check 的状态机（两个 bug，测试抓出来的）。

bug 1：恢复通知永远发不出去
    判断写成 `elif (not stale) and last is False` ——
    「上次是停摆(True)，现在好了」这个分支根本进不来。
    应该判断 `last is True`。

bug 2：刚启动时可能误报一次
    进程刚起来、第一轮巡检还没跑（last_scan_ts=0 → stale=True），
    如果自检先跑，就会推一条「从未成功巡检」的告警。
    改为：状态未知（None）时只记录、不告警。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

OLD = '''    stale, age = scan_is_stale()
    last = _self_check_state["stale"]

    if stale and last is not True:'''
NEW = '''    stale, age = scan_is_stale()
    last = _self_check_state["stale"]

    # 状态未知（刚启动/还没跑过自检）：只记录，不告警。
    # 否则进程重启后第一轮巡检之前的 5 分钟窗口会误报一次「从未巡检」。
    if last is None:
        _self_check_state["stale"] = stale
        return

    if stale and last is not True:'''

OLD2 = '''    elif (not stale) and last is False:'''
NEW2 = '''    elif (not stale) and last is True:'''


def main():
    t = APP.read_text(encoding="utf-8")
    n = 0
    for old, new, label in [(OLD, NEW, "启动时不误报"),
                            (OLD2, NEW2, "恢复通知能发出")]:
        if old in t:
            t = t.replace(old, new, 1)
            print("  ✅ %s" % label)
            n += 1
        else:
            print("  ⚠️ 未匹配：%s" % label)
    if n:
        APP.write_text(t, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
