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
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
MAGIC_VEC = 0x43455646  # "FVEC"
VERSION = 1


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
        self.dim = int(dim)
        self.ids = np.asarray(ids, dtype=np.int64) if ids is not None else np.array([], dtype=np.int64)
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
            proc = subprocess.run([str(exe), "build", "--vectors", str(vec_path),
                                   "--index", str(idx_path), "--k", str(kk),
                                   "--iters", str(int(iters))],
                                  capture_output=True)
            if proc.returncode != 0:
                obj.engine = "numpy"
                return obj
            obj._index_bytes = idx_path.read_bytes()
            obj.engine = "native"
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
        path = Path(path)
        if path.suffix == ".npz":
            data = np.load(path)
            return cls(data["vectors"].shape[1], ids=data["ids"],
                       vectors=data["vectors"], path=path)
        obj = cls(0, path=path)
        obj._index_bytes = path.read_bytes()
        obj.engine = "native"
        # dim 从文件头读：magic(4) + version(4) + dim(4) + n(8)
        obj.dim = int(struct.unpack_from("<I", obj._index_bytes, 8)[0])
        obj.n = int(struct.unpack_from("<Q", obj._index_bytes, 12)[0])
        return obj

    # ---------- 检索 ----------
    def search(self, query, topk=10, nprobe=8):
        """返回 [(id, score), ...]，按 score 降序。"""
        return self.search_many([query], topk=topk, nprobe=nprobe)[0]

    def search_many(self, queries, topk=10, nprobe=8, timing=None):
        """批量检索：一次进程调用算完所有查询（避免每条都加载一遍索引）。

        timing 传一个 dict 进来，会填 load_ms / scan_ms（原生工具从 stderr 回报）：
        这两个数分开看才公平 —— 索引加载是「启动成本」，扫描才是「每条查询的成本」。
        """
        mat = _normalize(np.asarray(queries, dtype=np.float32))
        if self.engine == "native" and self.path and self.path.suffix == ".vdb":
            out = self._search_native(mat, topk, nprobe, timing)
            if out is not None:
                return out
        return [self._search_numpy(q, topk) for q in mat]

    def _search_native(self, mat, topk, nprobe, timing=None):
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
        if self.vectors is None:
            raise RuntimeError("numpy 引擎缺少 vectors（原生索引需要 vdb.exe 才能搜）")
        scores = self.vectors @ q
        k = min(int(topk), scores.shape[0])
        idx = np.argpartition(-scores, k - 1)[:k]
        idx = idx[np.argsort(-scores[idx])]
        return [(int(self.ids[i]), float(scores[i])) for i in idx]

    # ---------- 运维 ----------
    def stats(self):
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
