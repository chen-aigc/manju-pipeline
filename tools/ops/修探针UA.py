# -*- coding: utf-8 -*-
"""换 HTTPS 前必须修：探针的 User-Agent 会触发 nginx 的 UA 黑名单。

现象（刚在服务器上实测）：
    UA=curl/8.0                        → 403
    UA=Python-urllib/3.12              → 403
    UA=Mozilla/5.0 ... Chrome/120      → 200

探针用 urllib 默认 UA（Python-urllib/x.y）→ 一旦把 agent.json 的 server
改成 https://chen-itops.cn，上报会被自己服务器的安全规则拦成 403。

修法：探针上报时显式带一个自定义 UA（不含黑名单关键词）。
     不去动 nginx 的黑名单 —— 那是防护，不该为了内部脚本开口子。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

AGENT = Path(r"D:\deepseek文件区\github-it-monitor\probe_agent.py")

OLD = '''    req = urllib.request.Request(url, data=payload, method="POST")'''
NEW = '''    req = urllib.request.Request(url, data=payload, method="POST")
    # 自定义 UA：服务器 nginx 有 UA 黑名单（curl/python/wget/postman... 直接 403），
    # 用 urllib 默认的 "Python-urllib/x.y" 会被自己的防护拦掉。
    req.add_header("User-Agent", "it-monitor-probe/1.0")'''


def main():
    t = AGENT.read_text(encoding="utf-8")
    if "it-monitor-probe/1.0" in t:
        print("  - 已改过")
        return 0
    if t.count(OLD) != 1:
        print("  ⚠️ 锚点不唯一/未找到：%d 次" % t.count(OLD))
        # 打印可疑行，便于定位
        for i, l in enumerate(t.split("\n"), 1):
            if "urllib.request.Request" in l:
                print("   %4d %s" % (i, l.strip()))
        return 1
    AGENT.write_text(t.replace(OLD, NEW, 1), encoding="utf-8")
    print("  ✅ probe_agent.py：上报时带自定义 User-Agent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
