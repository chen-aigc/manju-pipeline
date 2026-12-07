# -*- coding: utf-8 -*-
"""看 it-monitor 最近一次 CI 运行的结果与失败步骤（只读）。

token 从环境变量读，**不写死在代码里**：
    2026-12-07 GitHub Push Protection 拦下了这个仓库的一次 push，
    原因就是本文件第 9 行硬编码了 PAT（个人访问令牌）——
    GitHub 的 secret scanning 会把 `ghp_...` 判为泄露并阻断推送。

用法：
    $env:GITHUB_TOKEN="ghp_xxx"     # PowerShell
    export GITHUB_TOKEN="ghp_xxx"   # bash
    python tools/ops/查看监控CI日志.py

只需要读权限（fine-grained token 勾 Actions: Read 即可）。
"""
import json
import os
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

TOK = os.environ.get("GITHUB_TOKEN", "").strip()
REPO = "chen-aigc/it-monitor"


def api(url):
    req = urllib.request.Request(url, headers={"Authorization": "token " + TOK,
                                               "User-Agent": "c"})
    raw = urllib.request.urlopen(req, timeout=30).read()
    try:
        return json.loads(raw)
    except Exception:  # noqa: BLE001
        return raw


def main():
    if not TOK:
        print("  需要环境变量 GITHUB_TOKEN（GitHub 个人访问令牌，读取 Actions 即可）")
        print('  PowerShell:  $env:GITHUB_TOKEN="ghp_xxx"')
        return 1

    runs = api("https://api.github.com/repos/%s/actions/runs?per_page=1" % REPO)
    if not runs.get("workflow_runs"):
        print("  没有运行记录")
        return 0
    run = runs["workflow_runs"][0]
    print("  run #%s  %s  %s" % (run["run_number"], run["status"], run["conclusion"]))

    jobs = api("https://api.github.com/repos/%s/actions/runs/%s/jobs"
               % (REPO, run["id"]))
    job_list = jobs.get("jobs") or []
    print("  jobs: %d" % len(job_list))
    for j in job_list:
        print("    %s → %s" % (j["name"], j["conclusion"]))
        for s in j.get("steps", []):
            print("       - %-30s %s" % (s["name"], s["conclusion"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
