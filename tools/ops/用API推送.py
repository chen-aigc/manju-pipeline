# -*- coding: utf-8 -*-
"""用 GitHub REST API 推送本地提交（绕过 git 协议 —— github.com:443 连不上时的备选）。

为什么需要：
    这台机器到 github.com:443 的 git 通道经常被重置 / 超时（Recv failure / Could not connect），
    但 api.github.com 一直可用（之前建仓库、查 CI 都是走它）。
    所以用 Git Data API 手工做一次 push：
        取远端 head → 逐个提交建 blob/tree/commit → 更新 ref

用法：
    $env:GITHUB_TOKEN="ghp_xxx"
    python tools/ops/用API推送.py <仓库目录> <owner/repo> [分支] [起始引用]

    起始引用默认 origin/main（即「从上次同步的位置开始推」）。
    推送完会更新本地 refs/remotes/origin/<分支>，这样 git status 也一致。

限制：
    · 只处理普通文件（blob），符号链接/子模块不支持（本项目没有）
    · 文件大小受 API 限制（<100MB），本项目远小于此
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TOK = os.environ.get("GITHUB_TOKEN", "").strip()
API = "https://api.github.com"


def api_get(url):
    req = urllib.request.Request(url, headers={
        "Authorization": "token " + TOK, "User-Agent": "dsh", "Accept": "application/vnd.github+json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def api_post(url, payload, method="POST"):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "token " + TOK, "User-Agent": "dsh",
        "Content-Type": "application/json", "Accept": "application/vnd.github+json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def git(repo, *args, binary=False):
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("git %s 失败: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")[:200]))
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def main():
    if len(sys.argv) < 3:
        print("用法: python 用API推送.py <仓库目录> <owner/repo> [分支] [起始引用]")
        return 1
    if not TOK:
        print("  需要环境变量 GITHUB_TOKEN")
        return 1

    repo = Path(sys.argv[1])
    full = sys.argv[2]
    branch = sys.argv[3] if len(sys.argv) > 3 else "main"
    base_ref = sys.argv[4] if len(sys.argv) > 4 else "origin/%s" % branch

    # 1. 远端 head
    ref = api_get("%s/repos/%s/git/ref/heads/%s" % (API, full, branch))
    remote_sha = ref["object"]["sha"]
    print("  远端 %s = %s" % (branch, remote_sha[:8]))

    # 2. 本地待推提交
    commits = git(repo, "rev-list", "--reverse", "%s..HEAD" % base_ref).split()
    if not commits:
        print("  没有待推提交（本地已同步）")
        return 0
    print("  待推 %d 个提交" % len(commits))

    parent = remote_sha
    for sha in commits:
        subject = git(repo, "log", "-1", "--pretty=%s", sha).strip()
        body = git(repo, "log", "-1", "--pretty=%b", sha).strip()
        message = subject + ("\n\n" + body if body else "")

        # 3. 该提交相对父提交的改动
        raw = git(repo, "diff-tree", "--no-commit-id", "--name-status", "-r", sha)
        entries = []
        for line in raw.strip().split("\n"):
            if not line.strip():
                continue
            parts = line.split("\t")
            status, path = parts[0], parts[-1]
            if status == "D":
                entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None})
                continue
            content = git(repo, "show", "%s:%s" % (sha, path), binary=True)
            blob = api_post("%s/repos/%s/git/blobs" % (API, full),
                            {"content": content.decode("utf-8", "surrogateescape") if False else
                             __import__("base64").b64encode(content).decode(),
                             "encoding": "base64"})
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        print("    %s  %s（%d 个文件）" % (sha[:8], subject[:50], len(entries)))

        # 4. 基于父 tree 建新 tree
        parent_commit = api_get("%s/repos/%s/git/commits/%s" % (API, full, parent))
        tree = api_post("%s/repos/%s/git/trees" % (API, full),
                        {"base_tree": parent_commit["tree"]["sha"], "tree": entries})

        # 5. 建 commit
        new_commit = api_post("%s/repos/%s/git/commits" % (API, full),
                              {"message": message, "tree": tree["sha"], "parents": [parent]})
        parent = new_commit["sha"]

    # 6. 更新 ref（非强制，防止覆盖别人的提交）
    api_post("%s/repos/%s/git/refs/heads/%s" % (API, full, branch),
             {"sha": parent, "force": False}, method="PATCH")
    print("  ✅ 已推送，远端现在 %s" % parent[:8])

    # 7. 同步本地远端引用
    subprocess.run(["git", "update-ref", "refs/remotes/origin/%s" % branch, parent],
                   cwd=str(repo), capture_output=True)
    print("  远程跟踪引用已更新（git status 会显示已同步）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
