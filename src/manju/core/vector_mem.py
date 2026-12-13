# -*- coding: utf-8 -*-
"""语义记忆库：向量索引 + 检索 + 去重。

解决的问题：
    memory.py 的 rolling_summary 只取「最近 5 条」。
    但镜 20 真正需要的是「和镜 20 相关」的信息——
    可能是要交代角色第一次受伤（镜 03），也可能是伏笔（镜 12），
    全在最近 5 条之外。

设计取舍：
    · 存储用 SQLite 单表，不用外部向量库（一个人用，几万条足够）
    · 检索用 numpy 全量余弦（几万条 × 512 维，几十毫秒）
    · 不引入 sqlite-vec 扩展：要编译、要平台匹配，换机器就挂
    · 向量由 embedding 插件提供，没 Key 时退回 mock（只能跑通流程）

与 memory.py 的分工：
    memory.py        结构化记忆（角色/道具/世界观）——结构化字段直接查
    vector_mem.py    非结构化记忆（摘要/事件/台词）——语义检索
"""
import json
import math
import os
import sqlite3
import time
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


DEFAULT_DB = "semantic_memory.db"

# 检索/去重的默认参数
RETRIEVE_TOP_K = 5
DEDUP_SIM = 0.92


def _cosine(a, b):
    """余弦相似度（纯 Python 兜底实现）。"""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


class VectorMemory:
    """一集/一个项目的语义记忆。

    用法：
        vm = VectorMemory(chapter_dir, embedder)
        vm.add("镜03：林越左肩被砍，血顺着胳膊流", kind="event", shot=3)
        hits = vm.retrieve("林越身上还有伤吗", k=5)
        dup = vm.is_duplicate("林越左肩受了伤")
    """

    def __init__(self, base_dir, embedder=None, db_name=DEFAULT_DB):
        """base_dir 存 SQLite；embedder 缺省时检索直接返回空（不报错）。"""
        self.base = Path(base_dir)
        self.base.mkdir(parents=True, exist_ok=True)
        self.db_path = self.base / db_name
        self.embedder = embedder
        # 加速检索：native/go 时在这里缓存一个 .vdb 索引（按条数失效）
        self._vec_index = None
        self._vec_index_n = -1
        self._id_map = {}
        self._init_db()

    # ---------------- 建表 ----------------
    def _init_db(self):
        """建表：向量存 JSON 文本（几万条规模下够用，也方便人工排查）。"""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS items (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    text      TEXT NOT NULL,
                    kind      TEXT DEFAULT '',
                    shot      INTEGER DEFAULT 0,
                    chapter   INTEGER DEFAULT 0,
                    dim       INTEGER DEFAULT 0,
                    vector    TEXT NOT NULL,
                    created   REAL NOT NULL
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_kind ON items(kind, shot)")
            conn.commit()

    # ---------------- 写入 ----------------
    def add(self, text, kind="", shot=0, chapter=0, skip_dup=True,
            dedup_sim=DEDUP_SIM):
        """写入一条记忆。

        Args:
            text:      原文（保留，用于回溯）
            kind:      event / summary / dialogue / note
            shot:      关联镜头序号（0 = 不关联）
            chapter:   集数
            skip_dup:  True 时先做语义去重，重复就不写

        Returns:
            int: 新记录 id；重复返回 0
        """
        text = (text or "").strip()
        if not text:
            return 0

        if skip_dup and self.is_duplicate(text, dedup_sim):
            return 0

        vec = self._embed_one(text)
        if vec is None:
            return 0

        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.execute(
                "INSERT INTO items (text, kind, shot, chapter, dim, vector, created)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (text, kind, int(shot or 0), int(chapter or 0),
                 len(vec), json.dumps(vec), time.time()))
            conn.commit()
            return int(cur.lastrowid or 0)

    def add_many(self, pairs):
        """批量写入 [(text, kind, shot), ...]。"""
        ids = []
        for item in pairs:
            if isinstance(item, (list, tuple)):
                text = item[0]
                kind = item[1] if len(item) > 1 else ""
                shot = item[2] if len(item) > 2 else 0
            else:
                text, kind, shot = item, "", 0
            ids.append(self.add(text, kind=kind, shot=shot))
        return ids

    # ---------------- 检索 ----------------
    def retrieve(self, query, k=RETRIEVE_TOP_K, kinds=None,
                 exclude_shots=None, min_sim=0.0):
        """按语义相关度返回最相关的 k 条。

        Args:
            query:         查询文本（一般是当前镜的描述或动作）
            k:             返回条数
            kinds:         只看这些 kind（None = 全部）
            exclude_shots: 排除这些镜头序号（通常是当前镜及之后）
            min_sim:       相似度下限

        Returns:
            [{"text":..., "shot":..., "kind":..., "score":...}, ...]
        """
        query = (query or "").strip()
        if not query:
            return []

        qvec = self._embed_one(query)
        if qvec is None:
            return []

        # 加速路径：Go 常驻 / 原生 IVF。失败或未开启则走下面的 numpy 全量
        accel = self._search_accel(qvec, max(int(k) * 3, int(k)),
                                   kinds=kinds, exclude_shots=exclude_shots,
                                   min_sim=min_sim)
        if accel is not None:
            return accel[:int(k)]

        rows = self._load_rows(kinds)
        if not rows:
            return []

        skip = set(int(s) for s in (exclude_shots or []) if s)

        scored = []
        for row in rows:
            if skip and int(row["shot"]) in skip:
                continue
            s = _cosine(qvec, row["vector"])
            if s < min_sim:
                continue
            scored.append((s, row))

        scored.sort(key=lambda x: -x[0])
        out = []
        for s, row in scored[:int(k)]:
            out.append({
                "text": row["text"],
                "kind": row["kind"],
                "shot": row["shot"],
                "score": round(s, 4),
            })
        return out

    def is_duplicate(self, text, threshold=DEDUP_SIM):
        """语义去重：和已有记忆太像就返回 True。"""
        text = (text or "").strip()
        if not text:
            return False

        vec = self._embed_one(text)
        if vec is None:
            return False

        accel = self._search_accel(vec, 1, min_sim=float(threshold))
        if accel is not None:
            return bool(accel)

        for row in self._load_rows():
            if _cosine(vec, row["vector"]) >= float(threshold):
                return True
        return False

    # ---------------- 回溯 ----------------
    def get_shot_texts(self, shot):
        """取某一镜关联的所有记忆原文（回溯用）。"""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                "SELECT id, text, kind, shot FROM items WHERE shot = ?"
                " ORDER BY id", (int(shot or 0),))
            return [dict(r) for r in cur.fetchall()]

    def stats(self):
        """记忆条数（总数 + 按 kind 分组）。"""
        with sqlite3.connect(str(self.db_path)) as conn:
            n = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
            k = conn.execute(
                "SELECT kind, COUNT(*) FROM items GROUP BY kind").fetchall()
        return {"total": int(n), "by_kind": dict(k)}

    def clear(self):
        """清空记忆（测试/重跑用；不动表结构）。"""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("DELETE FROM items")
            conn.commit()

    # ---------------- 加速检索 ----------------
    def _backend(self):
        """检索后端：numpy（默认）/ native（vdb.exe）/ go（常驻服务）。"""
        return (os.environ.get("MANJU_VECTOR_BACKEND") or "numpy").lower()

    def _load_rows_with_id(self, kinds=None):
        """带 id 的行（加速检索要把向量 id 映射回原文）。"""
        sql = "SELECT id, text, kind, shot, vector FROM items"
        args = []
        if kinds:
            if isinstance(kinds, str):
                kinds = [kinds]
            sql += f' WHERE kind IN ({",".join("?" * len(kinds))})'
            args = list(kinds)
        rows = []
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute(sql, args):
                try:
                    vec = json.loads(r["vector"])
                except Exception:  # noqa: BLE001
                    continue
                rows.append({"id": int(r["id"]), "text": r["text"],
                             "kind": r["kind"], "shot": r["shot"],
                             "vector": vec})
        return rows

    def _ensure_index(self):
        """按条数缓存索引：记忆变了才重建（建索引 <1s，条数不变时零成本）。"""
        if self._backend() == "numpy":
            return None
        rows = self._load_rows_with_id()
        if not rows:
            return None
        if self._vec_index is not None and len(rows) == self._vec_index_n:
            return self._vec_index
        try:
            import numpy as np

            from .vectordb import VectorIndex

            mat = np.array([r["vector"] for r in rows], dtype=np.float32)
            k = max(1, min(int(len(rows) ** 0.5), 256))
            idx = VectorIndex.build(mat, ids=[r["id"] for r in rows], k=k)
            if idx.engine != "native":
                # 没编译原生工具：加速层不可用，退回 numpy
                return None
            idx.save(self.base / "semantic_mem.vdb")
            if self._backend() == "go":
                try:
                    idx.reload_go()
                except Exception as exc:  # noqa: BLE001
                    print(f"[语义记忆] Go 不可用，改用本地原生检索：{exc}")
            self._vec_index = idx
            self._vec_index_n = len(rows)
            self._id_map = {r["id"]: r for r in rows}
            return idx
        except Exception as exc:  # noqa: BLE001
            print(f"[语义记忆] 建索引失败，退回 numpy：{exc}")
            return None

    def _search_accel(self, qvec, topk, kinds=None, exclude_shots=None, min_sim=0.0):
        """返回加速检索结果；不可用/出错返回 None（调用方走 numpy）。"""
        if self._backend() not in ("native", "go"):
            return None
        idx = self._ensure_index()
        if idx is None:
            return None
        try:
            if self._backend() == "go":
                hits = idx.search_via_go([qvec], topk=topk, nprobe=idx.k)[0]
            else:
                hits = idx.search(qvec, topk=topk, nprobe=idx.k)
        except Exception as exc:  # noqa: BLE001
            print(f"[语义记忆] 加速检索失败，退回 numpy：{exc}")
            return None

        skip = set(int(s) for s in (exclude_shots or []) if s)
        wanted = set(kinds) if isinstance(kinds, str) else set(kinds or [])
        out = []
        for rid, score in hits:
            row = self._id_map.get(int(rid))
            if row is None:
                continue
            if skip and int(row["shot"]) in skip:
                continue
            if wanted and row["kind"] not in wanted:
                continue
            if score < float(min_sim):
                continue
            out.append({"text": row["text"], "kind": row["kind"],
                        "shot": row["shot"], "score": round(float(score), 4)})
        return out

    # ---------------- 内部 ----------------
    def _load_rows(self, kinds=None):
        """numpy 兜底路径用：把匹配 kind 的行连同向量一次读进内存。"""
        sql = "SELECT text, kind, shot, vector FROM items"
        args = []
        if kinds:
            if isinstance(kinds, str):
                kinds = [kinds]
            sql += f' WHERE kind IN ({",".join("?" * len(kinds))})'
            args = list(kinds)
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(sql, args)
            rows = []
            for r in cur.fetchall():
                try:
                    vec = json.loads(r["vector"])
                except Exception:  # noqa: BLE001
                    continue
                rows.append({"text": r["text"], "kind": r["kind"],
                             "shot": r["shot"], "vector": vec})
            return rows

    def _embed_one(self, text):
        """单条向量化。没配 embedder 时返回 None。"""
        if self.embedder is None:
            return None
        try:
            res = self.embedder.embed([text])
        except Exception as exc:  # noqa: BLE001
            print(f"[语义记忆] 向量化失败（跳过）：{exc}")
            return None
        vecs = getattr(res, "vectors", None) or []
        if not vecs:
            return None
        return vecs[0]
