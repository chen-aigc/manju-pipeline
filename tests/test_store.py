# -*- coding: utf-8 -*-
"""JsonStore 测试：原子写、并发不丢更新、更新语义。

为什么重要：
    2026-11-26 之前踩过一次 —— 4 个进程各写 25 次，只留了 22 次，
    **78% 写入丢失**。修法是加跨进程文件锁 + mtime 变更检测。
    这组测试就是防止那个 bug 回来。
"""
import json
import threading

import pytest

from manju.core.store import JsonStore


class TestBasicUsage:
    def test_default_when_missing(self, tmp_path):
        s = JsonStore(tmp_path / "x.json", default=lambda: {"n": 0})
        assert s.load()["n"] == 0

    def test_save_and_reload(self, tmp_path):
        p = tmp_path / "x.json"
        s = JsonStore(p, default=dict)
        with s as d:
            d["k"] = "v"
        # 新实例读同一个文件
        s2 = JsonStore(p, default=dict)
        assert s2.load()["k"] == "v"

    def test_atomic_write_no_partial_file(self, tmp_path):
        """写完后文件必须是完整 JSON，不能是半截。"""
        p = tmp_path / "x.json"
        s = JsonStore(p, default=dict)
        with s as d:
            d["big"] = "x" * 100000
        # 能正常解析
        data = json.loads(p.read_text(encoding="utf-8"))
        assert len(data["big"]) == 100000


class TestUpdateSemantics:
    def test_update_returns_data(self, tmp_store):
        """update(fn) 的 fn 必须**返回** data。"""

        def bump(d):
            d["n"] = d.get("n", 0) + 1
            return d

        ok, res = tmp_store.update(bump)
        assert ok
        assert res["n"] == 1

    def test_update_none_raises(self, tmp_store):
        """fn 返回 None 会抛 TypeError（历史坑：静默不保存）。

        之前写成了：
            store.update(lambda d: d.__setitem__("n", 1))
        __setitem__ 返回 None → 静默不保存，但 update 仍返回成功。
        测并发时跑 200 次实际一次都没落盘，查了半天。
        """
        with pytest.raises(TypeError, match="必须返回 data"):
            tmp_store.update(lambda d: d.__setitem__("n", 1))

    def test_update_exception_returns_false(self, tmp_store):
        """fn 抛异常时返回 (False, exc)，不往外抛。"""

        def boom(d):
            raise ValueError("炸了")

        ok, err = tmp_store.update(boom)
        assert not ok
        assert isinstance(err, ValueError)


class TestConcurrency:
    def test_no_lost_update_single_thread(self, tmp_store):
        """单线程 100 次读改写，一次都不能丢。"""

        def bump(d):
            d["n"] = d.get("n", 0) + 1
            return d

        for _ in range(100):
            tmp_store.update(bump)
        assert tmp_store.load()["n"] == 100

    def test_no_lost_update_multi_thread(self, tmp_store):
        """8 线程 × 25 次 = 200 次，一次都不能丢。

        这是历史上真实丢过 78% 的场景。
        """
        threads = 8
        rounds = 25

        def worker():
            def bump(d):
                d["n"] = d.get("n", 0) + 1
                return d
            for _ in range(rounds):
                tmp_store.update(bump)

        ts = [threading.Thread(target=worker) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

        assert tmp_store.load()["n"] == threads * rounds

    def test_concurrent_different_keys(self, tmp_store):
        """不同线程写不同 key，互不覆盖。"""

        def worker(key, val):
            def fn(d):
                d[key] = val
                return d
            tmp_store.update(fn)

        ts = [threading.Thread(target=worker, args=("k%d" % i, i))
              for i in range(10)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

        data = tmp_store.load()
        for i in range(10):
            assert data["k%d" % i] == i


class TestCrossProcessLock:
    def test_flock_acquire_release(self, tmp_store):
        """跨进程锁能正常拿和放。"""
        with tmp_store._flock():
            pass
        # 再拿一次不该死锁
        with tmp_store._flock():
            pass
