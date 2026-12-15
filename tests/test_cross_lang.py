# -*- coding: utf-8 -*-
"""跨语言一致性测试 + 鉴权测试：C++ 建索引 → Go 读 → 结果与暴力一致。

为什么必须有这个测试：
    一个 .vdb 格式三套实现，之前只有手工 demo 跑过一次 —— 所以补了这条一致性测试。
    这里起真实 Go 服务（临时端口 + token），把「C++ 写 → Go 读 → top-k」
    放进自动化测试，格式一改就会红。

约定：native/bin/vdb.exe 与 go-service/manju-service.exe 都在才跑，否则 skip。
"""
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core.vectordb import VectorIndex, find_binary  # noqa: E402

GO_EXE = ROOT / "go-service" / "manju-service.exe"
TOKEN = "test-token-123"


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_health(base_url, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base_url + "/health", timeout=1) as r:
                if json.loads(r.read().decode())["ok"]:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.2)
    return False


@pytest.fixture()
def go_service(tmp_path):
    if find_binary() is None or not GO_EXE.exists():
        pytest.skip("缺少 native/bin/vdb.exe 或 go-service/manju-service.exe")
    port = _free_port()
    base = "http://127.0.0.1:%d" % port
    proc = subprocess.Popen(
        [str(GO_EXE), "-addr", "127.0.0.1:%d" % port, "-workers", "1",
         "-state", str(tmp_path / "state.json"), "-token", TOKEN],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        if not _wait_health(base):
            pytest.skip("Go 服务没起来")
        yield base
    finally:
        proc.kill()
        proc.wait(timeout=10)


def test_token_required(go_service):
    """带 token 的接口在不带 token 时必须 401。"""
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(go_service + "/vdb/stats", timeout=5)
    assert exc.value.code == 401


def test_cpp_index_read_by_go(go_service, tmp_path):
    """C++ 建索引 → Go 加载 → top-k 与 numpy 全探测一致。"""
    rng = np.random.default_rng(3)
    vecs = rng.normal(size=(500, 32)).astype(np.float32)
    idx = VectorIndex.build(vecs, k=16)
    path = tmp_path / "x.vdb"
    idx.save(path)

    body = json.dumps({"path": str(path)}).encode()
    req = urllib.request.Request(go_service + "/vdb/reload", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "X-Manju-Token": TOKEN})
    with urllib.request.urlopen(req, timeout=10) as r:
        stats = json.loads(r.read().decode())["stats"]
    assert stats["n"] == 500 and stats["dim"] == 32

    queries = vecs[:3]
    q_body = json.dumps({"queries": [[float(x) for x in q] for q in queries],
                         "topk": 5, "nprobe": 16}).encode()
    req = urllib.request.Request(go_service + "/vdb/search", data=q_body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "X-Manju-Token": TOKEN})
    with urllib.request.urlopen(req, timeout=10) as r:
        results = json.loads(r.read().decode())["results"]
    assert len(results) == 3

    # numpy 精确基准（归一化后点积）
    v = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
    for query, got in zip(queries, results):
        q = query / np.linalg.norm(query)
        exact = np.argsort(-(v @ q))[:5]
        got_ids = [h["id"] for h in got]
        assert got_ids == [int(i) for i in exact], "C++ 建索引 / Go 检索结果与暴力不一致"


def test_cpp_index_via_python_client(go_service, tmp_path):
    """Python 客户端封装（带 token）走批量检索，与本地 C++ 检索一致。"""
    rng = np.random.default_rng(4)
    vecs = rng.normal(size=(300, 16)).astype(np.float32)
    idx = VectorIndex.build(vecs, k=8)
    path = tmp_path / "y.vdb"
    idx.save(path)
    import os

    os.environ["MANJU_GO_TOKEN"] = TOKEN
    try:
        idx.reload_go(base_url=go_service)
        got = idx.search_via_go(vecs[:2], topk=5, nprobe=8, base_url=go_service)
        local = [idx.search(vecs[i], topk=5, nprobe=8) for i in range(2)]
        assert [[i for i, _ in x] for x in got] == [[i for i, _ in x] for x in local]
    finally:
        os.environ.pop("MANJU_GO_TOKEN", None)
