# -*- coding: utf-8 -*-
"""测试所有写接口（POST/PUT/PATCH/DELETE），找出 500 错误。"""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

BASE = "http://127.0.0.1:8501"
PROJ = "断剑月白"


def http(method, path, data=None, token=None, timeout=30):
    url = BASE + path
    body = None
    headers = {"Content-Type": "application/json"}
    if data is not None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=body, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]
    except Exception as e:
        return 0, repr(e)


def main():
    st, body = http("POST", "/api/auth/login",
                    {"username": "admin", "password": "_3faij-45Ks3L63-9h"})
    if st != 200:
        print("登录失败：", st, body)
        return
    tok = json.loads(body)["token"]
    proj = urllib.parse.quote(PROJ)

    print("=" * 72)
    print("写接口测试")
    print("=" * 72)
    print()

    fails = []
    results = []

    def run(name, method, path, data=None, expect=(200, 201, 202, 204,
                                                   400, 403, 404, 409)):
        st, body = http(method, path, data, tok)
        mark = "✅" if st in expect else "❌"
        if st >= 500:
            fails.append((name, method, path, st, body))
        results.append((name, method, path, st, mark))
        extra = ""
        if st >= 500:
            extra = "  " + body[:100].replace("\n", " ")
        print("  %s %-3s %-44s %s%s" % (mark, method, path[:44], st, extra))

    # ---------- 基础写操作 ----------
    run("创建任务", "POST", "/api/jobs",
        {"project": "WriteTest", "chapter": 1, "target_shots": 1})

    run("改并发", "POST", "/api/jobs/concurrency", {"max_concurrent": 1})

    # ---------- 设置 ----------
    run("读设置", "GET", "/api/settings")
    run("写设置", "POST", "/api/settings", {})

    # ---------- 告警 ----------
    run("测试告警", "POST", "/api/alerts/test",
        {"level": "info", "message": "write-test"})
    run("改告警配置", "POST", "/api/alerts/config", {"min_level": "warn"})
    run("静音告警", "POST", "/api/alerts/mute",
        {"kind": "test", "seconds": 10})
    run("取消静音", "POST", "/api/alerts/mute", {"kind": "test", "unmute": True})
    run("确认告警", "POST", "/api/alerts/ack", {"all": True})

    # ---------- 预算 ----------
    run("改预算", "POST", "/api/alerts/budget",
        {"per_shot": 2.0, "per_job": 200, "daily": 300, "vram_mb": 5800})

    # ---------- 限速 ----------
    run("读限速", "GET", "/api/ratelimit")
    run("重置限速", "POST", "/api/ratelimit/reset")

    # ---------- 资源 ----------
    run("读资源", "GET", "/api/resources")
    run("清理预览", "POST", "/api/resources/cleanup",
        {"dry_run": True, "max_safety": "safe"})
    run("改资源策略", "POST", "/api/resources/policy", {"log_keep_days": 14})

    # ---------- 回滚策略 ----------
    run("读策略", "GET", "/api/rollback/policy")
    run("写策略", "POST", "/api/rollback/policy", {"default": "block"})
    run("等待队列", "GET", "/api/rollback/waiting")

    # ---------- 确认 ----------
    run("申请确认", "POST", "/api/confirm/request",
        {"op": "resource.cleanup", "params": {"max_safety": "safe"}})
    run("挂起列表", "GET", "/api/confirm/pending")
    run("确认历史", "GET", "/api/confirm/history")
    run("回滚预检", "POST", "/api/rollback/check",
        {"kind": "script", "name": PROJ, "chapter": 1, "version": "nonexistent"})

    # ---------- 版本 ----------
    run("归档剧本", "POST", "/api/versions/%s/1/script/archive" % proj,
        {"reason": "write-test"})

    # ---------- 快照 ----------
    run("创建快照", "POST", "/api/snapshots/%s" % proj,
        {"chapter": 1, "name": "write-test", "note": ""})

    # ---------- 批量 ----------
    run("批量操作列表", "GET", "/api/batch/ops")
    run("批量预览", "POST", "/api/batch/%s/1/preview" % proj,
        {"op": "redo", "shots": [1, 2]})

    # ---------- 素材 ----------
    run("素材清单", "GET", "/api/assets/%s/1" % proj)
    run("单镜详情", "GET", "/api/assets/%s/1/shot_001" % proj)

    # ---------- 音频/电台 ----------
    run("电台 schema", "GET", "/api/radio/schema")
    run("电台预览", "POST", "/api/radio/preview",
        {"title": "test", "host": "x", "segments": [
            {"kind": "speech", "text": "你好"}]})

    # ---------- 用户 ----------
    run("用户列表", "GET", "/api/users")
    run("创建临时用户", "POST", "/api/users",
        {"username": "tmpuser", "password": "tmp123456", "role": "viewer"})
    run("改临时用户", "PATCH", "/api/users/tmpuser", {"role": "operator"})
    run("改临时用户密码", "POST", "/api/users/tmpuser/password",
        {"new_password": "newpass123"})

    # ---------- 鉴权 ----------
    run("改密码", "POST", "/api/auth/password",
        {"new_password": "_3faij-45Ks3L63-9h"})
    run("登出", "POST", "/api/auth/logout", {})

    # ---------- 维护 ----------
    run("健康检查修复", "POST", "/api/health/fix", {})
    run("估算", "POST", "/api/estimate", {"project": PROJ, "chapter": 1})

    print()
    print("=" * 72)
    print("结果：%d 个接口，%d 个 500 错误" % (len(results), len(fails)))
    print("=" * 72)
    if fails:
        for name, m, p, code, body in fails:
            print("  ❌ %s  %s %s → %s" % (name, m, p, code))
            print("     %s" % body[:250].replace("\n", " "))


if __name__ == "__main__":
    main()
