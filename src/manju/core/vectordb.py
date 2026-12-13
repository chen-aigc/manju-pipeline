# -*- coding: utf-8 -*-
"""本地向量检索：优先用 native/vectordb（C++ IVF-Flat），没有就用 numpy 暴力算。

为什么需要：
    管线的「角色记忆 / 场景锚点 / 台词检索」本质都是「给我最像的 top-k」。
    数据量几万条、单机、要跟着仓库打包 —— 引 Milvus 这类服务端数据库不划算，
    所以做一个能落盘、能进程内检索的最小向量库。

两种引擎：
    native  native/bin/vdb.exe  build(search) 走 IVF：先算 query 和 k 个质心的相似度，
            只扫描最近的 nprobe 个倒排表 —— 千万级向量才有意义，这里几万条也够快
    numpy   暴力算余弦相似度，结果精确；作为「没编译原生工具」时的兜底

用法：
    from manju.core.vectordb import VectorIndex
    idx = VectorIndex.build(vectors, ids=range(len(vectors)), k=64)
    idx.save("roles.vdb")
    idx = VectorIndex.load("roles.vdb")
    print(idx.search(query, topk=5, nprobe=8))   # [(id, score), ...]
"""
import json
import os
import struct
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
MAGIC_VEC = 0x43455646  # "FVEC"
VERSION = 1
DEFAULT_GO_URL = "http://127.0.0.1:8600"


def _go_headers():
    """Go 服务要求的鉴权头（未配置 token 时为空，服务端也不校验）。"""
    token = os.environ.get("MANJU_GO_TOKEN", "")
    return {"X-Manju-Token": token} if token else {}


def find_binary():
    """找 vdb.exe：环境变量优先，其次仓库编译产物；没有返回 None。"""
    env = os.environ.get("MANJU_VDB_BIN")
    if env and Path(env).exists():
        return Path(env)
    for cand in (REPO_ROOT / "native" / "bin" / "vdb.exe",
                 REPO_ROOT / "native" / "bin" / "vdb"):
        if cand.exists():
            return cand
    return None


def _normalize(mat):
    """余弦相似度 = 归一化后点积；写入前统一归一化，检索就只剩点积。"""
    mat = np.asarray(mat, dtype=np.float32)
    if mat.ndim == 1:
        mat = mat.reshape(1, -1)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return mat / norms


def write_vectors(path, mat):
    """写 .f32：magic + dim + n + 数据（行主序），C++ 侧按这个格式读。"""
    mat = np.ascontiguousarray(mat, dtype=np.float32)
    n, dim = mat.shape
    with open(path, "wb") as f:
        f.write(struct.pack("<IIQ", MAGIC_VEC, dim, n))
        f.write(mat.tobytes())


class VectorIndex:
    """一个可落盘的 IVF-Flat 向量索引（自带 numpy 精确兜底）。"""

    def __init__(self, dim, ids=None, vectors=None, path=None, meta=None):
        """构造索引对象：vectors 在内存里时是 numpy 引擎，只有文件时是 native 引擎。"""
        self.dim = int(dim)
        self.k = 0
        self.ids = np.asarray(ids, dtype=np.int64) if ids is not None else np.array([], dtype=np.int64)
        self.n = int(len(self.ids))
        self.vectors = _normalize(vectors) if vectors is not None else None
        self.path = Path(path) if path else None
        self.meta = dict(meta or {})
        self.engine = "native" if find_binary() and self.path else "numpy"

    # ---------- 构建 / 持久化 ----------
    @classmethod
    def build(cls, vectors, ids=None, k=64, iters=8):
        """建索引：numpy 兜底时只是存归一化矩阵；原生时调 vdb build 落盘。"""
        mat = _normalize(vectors)
        n = mat.shape[0]
        ids = np.arange(n) if ids is None else np.asarray(ids, dtype=np.int64)
        if len(ids) != n:
            raise ValueError("ids 与 vectors 数量不一致")
        obj = cls(mat.shape[1], ids=ids, vectors=mat)
        exe = find_binary()
        if exe is None:
            obj.engine = "numpy"
            return obj
        tmpdir = Path(tempfile.mkdtemp(prefix="vdb-build-"))
        try:
            vec_path = tmpdir / "vectors.f32"
            idx_path = tmpdir / "index.vdb"
            write_vectors(vec_path, mat)
            kk = max(1, min(int(k), n))
            args = [str(exe), "build", "--vectors", str(vec_path),
                    "--index", str(idx_path), "--k", str(kk),
                    "--iters", str(int(iters))]
            # ids 不是 0..n-1 时必须显式传：否则检索返回的位置下标对不上业务 id
            if not (len(ids) == n and int(ids[0]) == 0 and int(ids[-1]) == n - 1):
                ids_path = tmpdir / "ids.txt"
                ids_path.write_text("\n".join(str(int(i)) for i in ids), encoding="utf-8")
                args += ["--ids", str(ids_path)]
            proc = subprocess.run(args, capture_output=True)
            if proc.returncode != 0:
                obj.engine = "numpy"
                return obj
            obj._index_bytes = idx_path.read_bytes()
            obj.engine = "native"
            # 必须记住 k/n：search 的「小索引全探测」靠 self.k 决定 nprobe，
            # 忘了赋值会让 nprobe=0 → C++ 侧退化成只扫 1 个桶 → 结果偶尔缺条（真踩过）
            obj.k = kk
            obj.n = n
            obj.meta["k"] = kk
            return obj
        finally:
            for p in tmpdir.glob("*"):
                try:
                    p.unlink()
                except OSError:
                    pass
            try:
                tmpdir.rmdir()
            except OSError:
                pass

    def save(self, path):
        """把原生索引字节写盘；numpy 引擎则存 .npz 方便复查。"""
        path = Path(path)
        if self.engine == "native" and getattr(self, "_index_bytes", None):
            path.write_bytes(self._index_bytes)
            self.path = path
            return path
        np.savez(str(path) + ".npz", ids=self.ids, vectors=self.vectors)
        self.path = Path(str(path) + ".npz")
        self.engine = "numpy"
        return self.path

    @classmethod
    def load(cls, path):
        """从 .vdb（原生索引）或 .npz（numpy 引擎）加载；.vdb 只读头部，向量留在磁盘。"""
        path = Path(path)
        if path.suffix == ".npz":
            data = np.load(path)
            return cls(data["vectors"].shape[1], ids=data["ids"],
                       vectors=data["vectors"], path=path)
        obj = cls(0, path=path)
        obj._index_bytes = path.read_bytes()
        obj.engine = "native"
        # 头部：magic(4)+version(4)+dim(4)+n(8)+k(4)+nprobe(4)
        obj.dim = int(struct.unpack_from("<I", obj._index_bytes, 8)[0])
        obj.n = int(struct.unpack_from("<Q", obj._index_bytes, 12)[0])
        obj.k = int(struct.unpack_from("<I", obj._index_bytes, 20)[0])
        return obj

    # ---------- 检索 ----------
    # 精确回退阈值：索引足够小时，与其赌 nprobe 的召回，不如直接全探测（=精确）
    EXACT_MAX_DEFAULT = 50000

    def _effective_nprobe(self, nprobe, exact_if_small=None):
        """小于阈值时强制全探测：这是「召回兜底」最省事的做法。"""
        if exact_if_small is None:
            exact_if_small = self.n and self.n <= int(
                os.environ.get("MANJU_VDB_EXACT_MAX", self.EXACT_MAX_DEFAULT))
        if exact_if_small and self.k:
            return self.k
        return nprobe

    def search(self, query, topk=10, nprobe=8, exact_if_small=None):
        """返回 [(id, score), ...]，按 score 降序。"""
        return self.search_many([query], topk=topk, nprobe=nprobe,
                                exact_if_small=exact_if_small)[0]

    def search_many(self, queries, topk=10, nprobe=8, timing=None,
                    exact_if_small=None):
        """批量检索：一次进程调用算完所有查询（避免每条都加载一遍索引）。

        timing 传一个 dict 进来，会填 load_ms / scan_ms（原生工具从 stderr 回报）：
        这两个数分开看才公平 —— 索引加载是「启动成本」，扫描才是「每条查询的成本」。
        """
        mat = _normalize(np.asarray(queries, dtype=np.float32))
        nprobe = self._effective_nprobe(nprobe, exact_if_small)
        if self.engine == "native" and self.path and self.path.suffix == ".vdb":
            out = self._search_native(mat, topk, nprobe, timing)
            if out is not None:
                return out
        return [self._search_numpy(q, topk) for q in mat]

    def _search_native(self, mat, topk, nprobe, timing=None):
        """调 vdb.exe 批量检索；返回每条的 [(id, score)]，工具不可用返回 None。"""
        exe = find_binary()
        if exe is None:
            self.engine = "numpy"
            return None
        with tempfile.TemporaryDirectory(prefix="vdb-q-") as td:
            qp = Path(td) / "q.f32"
            write_vectors(qp, mat)
            proc = subprocess.run([str(exe), "search", "--index", str(self.path),
                                   "--query", str(qp), "--topk", str(int(topk)),
                                   "--nprobe", str(int(nprobe))],
                                  capture_output=True)
        if proc.returncode != 0:
            return None
        if timing is not None:
            lines = proc.stderr.decode("utf-8", "replace").strip().splitlines()
            if lines:
                try:
                    timing.update(json.loads(lines[-1]))
                except ValueError:
                    pass
        out = [[] for _ in range(mat.shape[0])]
        for line in proc.stdout.decode("utf-8", "replace").splitlines():
            line = line.strip()
            if line:
                d = json.loads(line)
                out[int(d["q"])].append((int(d["id"]), float(d["score"])))
        return out

    def _search_numpy(self, q, topk):
        """numpy 全量点积（精确兜底）：只在内存里有 vectors 时可用。"""
        if self.vectors is None:
            raise RuntimeError("numpy 引擎缺少 vectors（原生索引需要 vdb.exe 才能搜）")
        scores = self.vectors @ q
        k = min(int(topk), scores.shape[0])
        idx = np.argpartition(-scores, k - 1)[:k]
        idx = idx[np.argsort(-scores[idx])]
        return [(int(self.ids[i]), float(scores[i])) for i in idx]

    # ---------- 运维 ----------
    def stats(self):
        """索引规模：原生读文件头，numpy 用内存数组；都返回 {engine, n, dim}(+k)。"""
        if self.engine == "native" and self.path and self.path.suffix == ".vdb":
            exe = find_binary()
            if exe:
                proc = subprocess.run([str(exe), "stats", "--index", str(self.path)],
                                      capture_output=True)
                if proc.returncode == 0:
                    d = json.loads(proc.stdout.decode("utf-8", "replace").strip() or "{}")
                    d["engine"] = "native"
                    return d
        return {"engine": "numpy", "n": len(self.ids), "dim": self.dim}

    # ---------- 检索服务化（Go）----------
    def search_via_go(self, queries, topk=10, nprobe=16, base_url=None, timeout=10):
        """走 Go 服务的检索接口：索引常驻 Go 内存，不建进程、不读盘。

        为什么检索放 Go：入库（Python）是低频的，检索是高频的；
        每次查询都起 vdb.exe 要重新读整个索引（10 万条 25MB 约 15ms），
        Go 服务启动时加载一次，之后单条查询降为亚毫秒。
        """
        base = (base_url or os.environ.get("MANJU_GO_SERVICE") or DEFAULT_GO_URL).rstrip("/")
        mat = _normalize(np.asarray(queries, dtype=np.float32))
        body = json.dumps({"queries": [[float(x) for x in q] for q in mat],
                           "topk": int(topk), "nprobe": int(nprobe)}).encode("utf-8")
        req = urllib.request.Request(base + "/vdb/search", data=body, method="POST",
                                     headers={"Content-Type": "application/json", **_go_headers()})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError) as exc:
            raise RuntimeError("Go 检索服务不可用：%s" % exc) from exc
        results = payload.get("results", [])
        # 批量返回是「每查询一个列表」；单条查询时服务端返回扁平列表
        if results and isinstance(results[0], dict):
            results = [results]
        return [[(int(r["id"]), float(r["score"])) for r in one] for one in results]

    def go_stats(self, base_url=None, timeout=10):
        """读 Go 侧索引状态（确认 reload 生效）。"""
        base = (base_url or os.environ.get("MANJU_GO_SERVICE") or DEFAULT_GO_URL).rstrip("/")
        req = urllib.request.Request(base + "/vdb/stats", headers=_go_headers())
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def reload_go(self, base_url=None, timeout=30):
        """入库重建索引后调用：让 Go 换新索引，不重启服务。"""
        base = (base_url or os.environ.get("MANJU_GO_SERVICE") or DEFAULT_GO_URL).rstrip("/")
        body = json.dumps({"path": str(self.path)}).encode("utf-8")
        req = urllib.request.Request(base + "/vdb/reload", data=body, method="POST",
                                     headers={"Content-Type": "application/json", **_go_headers()})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    # ---------- 增量维护（add / delete）----------
    def _run_update(self, args):
        """执行 vdb add/del 子命令，解析最后一行 JSON（n/k）。"""
        exe = find_binary()
        if exe is None:
            raise RuntimeError("增量维护需要 native/bin/vdb.exe")
        proc = subprocess.run([str(exe)] + args, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.decode("utf-8", "replace")[:300])
        return json.loads(proc.stdout.decode("utf-8", "replace").strip().splitlines()[-1])

    def add(self, vectors, ids=None, out=None):
        """增量加向量：复用已有质心，新向量按最近质心进倒排表。

        ids 为空则从「现有最大 id + 1」往后编；out 为空则原地更新。
        """
        mat = _normalize(vectors)
        exe = find_binary()
        if exe is None:
            raise RuntimeError("增量维护需要 native/bin/vdb.exe")
        target = Path(out) if out else self.path
        if target is None:
            raise RuntimeError("缺少索引路径")
        with tempfile.TemporaryDirectory(prefix="vdb-add-") as td:
            vec_path = Path(td) / "more.f32"
            write_vectors(vec_path, mat)
            args = ["add", "--index", str(self.path), "--vectors", str(vec_path),
                    "--out", str(target)]
            if ids is not None:
                args += ["--ids", ",".join(str(int(i)) for i in ids)]
            stats = self._run_update(args)
        self.path = target
        self._index_bytes = target.read_bytes()
        self.n = int(stats.get("n", self.n + mat.shape[0]))
        return stats

    def delete(self, ids, out=None):
        """按 id 删向量：过滤后重写索引（桶可能变空，查询时空桶自然跳过）。"""
        target = Path(out) if out else self.path
        if target is None:
            raise RuntimeError("缺少索引路径")
        stats = self._run_update(["del", "--index", str(self.path),
                                  "--ids", ",".join(str(int(i)) for i in ids),
                                  "--out", str(target)])
        self.path = target
        self._index_bytes = target.read_bytes()
        self.n = int(stats.get("n", max(0, self.n - len(ids))))
        return stats
