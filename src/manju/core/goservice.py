# -*- coding: utf-8 -*-
"""Go 服务层的 Python 客户端（任务队列 / worker 池的调用入口）。

为什么要有这一层：
    管线的编排逻辑还在 Python 里（插件、prompt、账本都在这边），但「起子进程
    跑一集、控并发、控超时、能取消」这些交给 Go 服务更稳。这里只做 HTTP 封装，
    让 Python 侧像调本地函数一样用它。

用法：
    from manju.core.goservice import GoService
    svc = GoService()                      # 默认 http://127.0.0.1:8600
    job_id, created = svc.submit("一集", ["python", "-m", "manju.core.orchestrator", ...])
    job = svc.wait(job_id)                 # 轮询到终态
    print(job["status"], job["stdout"][-500:])

设计取舍：
    · 不用 requests（少一个依赖），用标准库 urllib
    · wait() 用轮询而不是长连接：任务耗时分钟级，轮询够用且好调试
    · 出错时抛 GoServiceError，把服务端返回的 error 原样带出来
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8600"
FINAL_STATES = ("succeeded", "failed", "cancelled")


class GoServiceError(RuntimeError):
    """Go 服务返回错误，或连不上服务。"""


class GoService:
    """Go 任务服务的轻量客户端。"""

    def __init__(self, base_url=None, timeout=10, token=None):
        """base_url 默认读 MANJU_GO_SERVICE，token 默认读 MANJU_GO_TOKEN。"""
        self.base_url = (base_url or os.environ.get("MANJU_GO_SERVICE") or DEFAULT_URL).rstrip("/")
        self.timeout = timeout
        self.token = token if token is not None else os.environ.get("MANJU_GO_TOKEN", "")

    # ---------- 内部 ----------
    def _request(self, method, path, payload=None, extra_headers=None):
        """发一次 HTTP 请求并把错误统一成 GoServiceError（调用方只管业务）。"""
        url = self.base_url + path
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if self.token:
            headers["X-Manju-Token"] = self.token
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise GoServiceError("HTTP %s %s: %s" % (exc.code, path, detail)) from exc
        except urllib.error.URLError as exc:
            raise GoServiceError("连不上 Go 服务 %s：%s" % (self.base_url, exc.reason)) from exc
        try:
            return json.loads(body)
        except ValueError as exc:
            raise GoServiceError("服务返回的不是 JSON：%r" % body[:200]) from exc

    # ---------- 公开 API ----------
    def health(self):
        """探活：返回 {ok, workers, queued, running}；服务没起会抛 GoServiceError。"""
        return self._request("GET", "/health")

    def submit(self, name, argv, cwd="", timeout_sec=3600, idem_key=None, trace_id=None):
        """提交任务；返回 (job_id, created)。created=False 表示命中幂等 key 复用了旧任务。"""
        if not argv:
            raise GoServiceError("argv 不能为空")
        payload = {
            "name": name,
            "argv": list(argv),
            "cwd": cwd or "",
            "timeout_sec": int(timeout_sec),
        }
        if idem_key:
            payload["idem_key"] = idem_key
        extra = {"X-Trace-Id": trace_id or str(idem_key or "")} if (trace_id or idem_key) else None
        resp = self._request("POST", "/jobs", payload, extra_headers=extra)
        return resp["id"], bool(resp.get("created"))

    def get(self, job_id):
        """查单个任务状态。"""
        return self._request("GET", "/jobs/" + urllib.parse.quote(job_id))

    def list(self, status=None):
        """列任务，可按状态过滤。"""
        path = "/jobs" + (("?status=" + urllib.parse.quote(status)) if status else "")
        return self._request("GET", path).get("jobs", [])

    def cancel(self, job_id):
        """取消排队中/运行中的任务；已结束的任务会抛 GoServiceError。"""
        self._request("DELETE", "/jobs/" + urllib.parse.quote(job_id))
        return True

    def wait(self, job_id, poll=0.5, timeout=None):
        """轮询到终态；超时抛 TimeoutError（任务本身不会因此取消）。"""
        deadline = time.time() + (timeout or 24 * 3600)
        while True:
            job = self.get(job_id)
            if job.get("status") in FINAL_STATES:
                return job
            if time.time() > deadline:
                raise TimeoutError("等待任务 %s 超时（仍在 %s）" % (job_id, job.get("status")))
            time.sleep(poll)
