# -*- coding: utf-8 -*-
"""审计 github-it-monitor 的缺陷候选（只读，输出证据）。

目的：先把「云上这个监控系统到底有哪些缺陷」列全，再决定改哪个。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def read(rel):
    p = R / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


def main():
    app = read("app.py")
    idx = read("templates/index.html")
    login = read("templates/login.html")
    ng = read("deploy/nginx-locations.conf")
    dep = read("deploy.sh")
    svc = read("deploy/it-monitor.service")
    tests = read("tests/test_api.py")
    ai = read("ai_service.py")
    probe = read("probe_agent.py")

    print("=== 1) 认证与会话 ===")
    for pat, label in [
        (r'INIT_ADMIN_PASSWORD", "admin123"', "默认管理员密码 admin123"),
        (r"SESSION_COOKIE_SECURE", "Cookie 是否设 Secure"),
        (r"SESSION_COOKIE_SAMESITE", "Cookie 是否设 SameSite"),
        (r"session\.permanent\s*=\s*False", "会话是否永久（False=关浏览器即失效）"),
        (r"MAX_ATTEMPTS\s*=\s*(\d+)", "登录失败阈值"),
        (r"LOCKOUT_TIME\s*=\s*(\d+)", "锁定时长（秒）"),
    ]:
        m = re.search(pat, app)
        if m and m.groups():
            print("  %-34s → %s" % (label, m.group(1)))
        else:
            print("  %-34s → %s" % (label, "有" if m else "无（缺陷）"))

    print()
    print("=== 2) 数据库与并发 ===")
    print("  连接池: %s" % ("有" if "pool" in app.lower() and "ThreadPool" not in app else "无（每请求新建连接）"))
    print("  定时任务: %s" % ("进程内 APScheduler" if "BackgroundScheduler" in app else "无"))
    print("  多实例防重: %s" % ("有（锁）" if "GET_LOCK" in app or "lock_id" in app else "无（多副本会重复巡检）"))
    print("  DB 自动重连: %s" % ("有" if "ping(reconnect" in app else "无"))
    print("  扫描并发线程: %s" % re.search(r"ThreadPoolExecutor\(max_workers=(\w+)", app))

    print()
    print("=== 3) 告警链路 ===")
    print("  发送失败重试: %s" % ("有" if "retry" in app[app.find("send_webhook_alert"):][:800].lower() else "无"))
    print("  告警去重/抑制: %s" % ("有" if "last_alert" in app or "suppress" in app else "无（同一设备反复告警可能刷屏）"))
    print("  告警失败可观测: %s" % ("有" if "告警发送失败" in app else "无"))

    print()
    print("=== 4) AI 相关 ===")
    print("  API Key 存库: %s" % ("是（sys_config 明文）" if "ai_api_key" in app else "否"))
    print("  是否回传前端: %s" % ("否（只回 has_key）" if "has_key" in app else "是（缺陷）"))
    print("  输入长度上限: %s" % (re.search(r"max_len=(\d+)", ai).group(1) if re.search(r"max_len=(\d+)", ai) else "无"))
    print("  输出可执行: %s" % ("否（只渲染文本）" if "不解析" in ai or "text" in ai else "需确认"))
    print("  超时/重试: max_tokens=%s timeout=%s"
          % (re.search(r"max_tokens=(\d+)", ai).group(1) if re.search(r"max_tokens=(\d+)", ai) else "?",
             re.search(r"timeout=(\d+)", ai).group(1) if re.search(r"timeout=(\d+)", ai) else "?"))

    print()
    print("=== 5) 前端 ===")
    print("  innerHTML 次数: %d" % idx.count("innerHTML"))
    print("  CDN 外链数: %d（断网/被墙则样式全丢）" % len(re.findall(r"https://cdn\.", idx)))
    print("  SRI 完整性校验: %s" % ("有" if "integrity=" in idx else "无"))
    print("  CSP 头: %s" % ("有" if "Content-Security-Policy" in idx or "Content-Security-Policy" in ng else "无"))

    print()
    print("=== 6) Nginx / 部署 ===")
    for kw, label in [("limit_req", "限流"), ("limit_conn", "并发连接限制"),
                      ("client_max_body_size", "请求体上限"),
                      ("add_header", "安全响应头"), ("ssl", "HTTPS"),
                      ("access_log", "访问日志")]:
        print("  %-16s %s" % (label, "有" if kw in ng else "无"))
    print("  deploy.sh set -e: %s" % ("有" if "set -e" in dep else "无"))
    print("  systemd 加固项: %s" % ("有（NoNewPrivileges 等）"
                                   if "NoNewPrivileges" in svc else "无（只有 Restart/User）"))

    print()
    print("=== 7) 测试覆盖 ===")
    routes = re.findall(r"@app\.route\(\s*[\"']([^\"']+)", app)
    print("  路由 %d 个；测试文件里点名的路径 %d 个"
          % (len(routes), sum(1 for r in routes if r in tests)))
    missing = [r for r in routes if r not in tests]
    print("  测试没覆盖的: %s" % (missing[:10] or "无"))

    print()
    print("=== 8) 探针 ===")
    token_cmp = re.search(r"if token != PROBE_TOKEN", app)
    print("  令牌比对: %s" % ("普通 !=（非常量时间）" if token_cmp else "?") )
    print("  探针零依赖: %s" % ("是" if "import requests" not in probe else "否（依赖 requests）"))
    print("  上报条数上限: %s" % (re.search(r"results\[:(\d+)\]", app).group(1)
                                if re.search(r"results\[:(\d+)\]", app) else "无"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
