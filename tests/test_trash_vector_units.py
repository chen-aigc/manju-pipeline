# -*- coding: utf-8 -*-
"""补测：core.trash（回收站 move/restore/list/purge/cleanup）与 core.vector_mem（向量记忆）。

全部离线：临时目录 + 假 embedder，不连外部服务。
"""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from manju import config
from manju.core import trash as trash_mod
from manju.core.vector_mem import VectorMemory, _cosine


# --------------------------------------------------------------------------- trash
class TestTrashHelpers:
    def test_size(self, tmp_path):
        assert trash_mod._size(tmp_path / "missing") == 0
        f = tmp_path / "a.bin"
        f.write_bytes(b"x" * 123)
        assert trash_mod._size(f) == 123
        d = tmp_path / "dir"
        (d / "sub").mkdir(parents=True)
        (d / "1.txt").write_bytes(b"a" * 10)
        (d / "sub" / "2.txt").write_bytes(b"b" * 20)
        assert trash_mod._size(d) == 30

    def test_disabled_manager(self):
        m = trash_mod.TrashManager(None)
        assert m.move([], op="x") is None
        assert m.restore("x") == (False, "回收站未启用")
        assert m.list() == []
        assert m.purge("x") == (False, "回收站未启用")
        assert m.purge_expired() == {"purged": 0, "freed_mb": 0}
        assert m.clear() == {"purged": 0, "freed_mb": 0}


class TestTrashMoveRestore:
    def test_move_files_and_dirs_manifest(self, tmp_path):
        m = trash_mod.TrashManager(tmp_path / "_trash", keep_days=5)
        a = tmp_path / "a.txt"
        a.write_bytes(b"a" * 100)
        d = tmp_path / "dir"
        d.mkdir()
        (d / "b.txt").write_bytes(b"b" * 50)
        missing = tmp_path / "nope.txt"
        tid = m.move([a, d, missing], op="batch.delete", user="admin", note="清理")
        assert tid is not None
        assert not a.exists() and not d.exists()
        mf = json.loads((tmp_path / "_trash" / tid / "manifest.json").read_text(encoding="utf-8"))
        assert mf["id"] == tid and mf["op"] == "batch.delete" and mf["user"] == "admin" and mf["note"] == "清理"
        assert mf["total_size"] == 150 and mf["total_mb"] == round(150 / 1024 / 1024, 2)
        assert mf["expires_days"] == 5 and mf["restored"] is False and mf["ts"]
        assert [it["name"] for it in mf["items"]] == ["a.txt", "dir"]
        assert [it["type"] for it in mf["items"]] == ["file", "dir"]
        assert mf["items"][0]["orig"] == str(a)

    def test_move_name_collision_and_empty_cases(self, tmp_path):
        m = trash_mod.TrashManager(tmp_path / "_trash")
        assert m.move([]) is None
        assert m.move([tmp_path / "nope1", tmp_path / "nope2"]) is None
        d1 = tmp_path / "d1"
        d2 = tmp_path / "d2"
        d1.mkdir()
        d2.mkdir()
        f1 = d1 / "same.txt"
        f2 = d2 / "same.txt"
        f1.write_bytes(b"1")
        f2.write_bytes(b"2")
        # 同一个 move 里重名 → 第二个改名 same_1.txt
        tid = m.move([f1, f2])
        assert tid is not None
        mf = json.loads((tmp_path / "_trash" / tid / "manifest.json").read_text(encoding="utf-8"))
        assert [it["name"] for it in mf["items"]] == ["same.txt", "same_1.txt"]
        assert (tmp_path / "_trash" / tid / "same_1.txt").exists()

    def test_move_failure_skips_and_returns_none(self, tmp_path, monkeypatch, capsys):
        m = trash_mod.TrashManager(tmp_path / "_trash")
        f = tmp_path / "x.txt"
        f.write_bytes(b"x")
        monkeypatch.setattr(trash_mod.shutil, "move", lambda *a, **k: (_ for _ in ()).throw(OSError("locked")))
        assert m.move([f]) is None
        assert "移动失败" in capsys.readouterr().out
        # 空目录被清掉，没有残留
        assert list((tmp_path / "_trash").iterdir()) == []

    def test_restore_success_and_dir_cleanup(self, tmp_path):
        m = trash_mod.TrashManager(tmp_path / "_trash")
        f = tmp_path / "orig" / "a.txt"
        f.parent.mkdir()
        f.write_bytes(b"data")
        tid = m.move([f], op="test")
        ok, detail = m.restore(tid)
        assert ok is True and detail["restored"] == 1 and detail["skipped"] == 0
        assert f.read_bytes() == b"data" and detail["details"][0]["orig"] == str(f)
        # 所有文件已移走，回收站条目只剩 manifest（保证可追溯）
        assert list((tmp_path / "_trash" / tid).iterdir()) == [tmp_path / "_trash" / tid / "manifest.json"]

    def test_restore_conflict_renames_and_partial(self, tmp_path):
        m = trash_mod.TrashManager(tmp_path / "_trash")
        f = tmp_path / "a.txt"
        f.write_bytes(b"old")
        g = tmp_path / "b.txt"
        g.write_bytes(b"b")
        tid = m.move([f, g])
        f.write_bytes(b"new-occupies-original")               # 原位置被占
        # 删除回收站里的 g → 模拟已丢失
        (tmp_path / "_trash" / tid / "b.txt").unlink()
        ok, detail = m.restore(tid)
        assert ok is True and detail["restored"] == 1 and detail["skipped"] == 1
        assert f.read_bytes() == b"new-occupies-original"     # 不覆盖
        restored = Path(detail["details"][0]["to"])
        assert restored.parent == tmp_path and restored.name.startswith("a_restored_") and restored.suffix == ".txt"
        assert restored.read_bytes() == b"old"
        assert detail["skipped_details"][0]["name"] == "b.txt"
        mf = json.loads((tmp_path / "_trash" / tid / "manifest.json").read_text(encoding="utf-8"))
        assert mf["restored"] is True and mf["restored_count"] == 1 and mf["restored_at"]

    def test_restore_errors(self, tmp_path):
        m = trash_mod.TrashManager(tmp_path / "_trash")
        assert m.restore("nope")[0] is False and "不存在" in m.restore("nope")[1]
        d = tmp_path / "_trash" / "bad"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text("{bad", encoding="utf-8")
        ok, msg = m.restore("bad")
        assert ok is False and "manifest 解析失败" in msg

    def test_restore_move_exception_skipped(self, tmp_path, monkeypatch):
        m = trash_mod.TrashManager(tmp_path / "_trash")
        f = tmp_path / "a.txt"
        f.write_bytes(b"x")
        tid = m.move([f])
        real_move = trash_mod.shutil.move
        monkeypatch.setattr(trash_mod.shutil, "move", lambda *a, **k: (_ for _ in ()).throw(OSError("deny")))
        ok, detail = m.restore(tid)
        assert ok is True and detail["restored"] == 0 and detail["skipped"] == 1
        monkeypatch.setattr(trash_mod.shutil, "move", real_move)


class TestTrashListPurge:
    def test_list_get_stats_and_age(self, tmp_path):
        m = trash_mod.TrashManager(tmp_path / "_trash", keep_days=7)
        assert m.list() == [] and m.get("x") is None and m.stats()["count"] == 0
        f1 = tmp_path / "1.txt"
        f1.write_bytes(b"1" * 10)
        t1 = m.move([f1], op="op1")
        f2 = tmp_path / "2.txt"
        f2.write_bytes(b"2" * 20)
        t2 = m.move([f2], op="op2")
        # 改一个 manifest 为很老的日期
        p1 = tmp_path / "_trash" / t1 / "manifest.json"
        d1 = json.loads(p1.read_text(encoding="utf-8"))
        d1["ts"] = "2000-01-01T00:00:00"
        p1.write_text(json.dumps(d1, ensure_ascii=False), encoding="utf-8")
        # 坏 manifest / 非目录会被跳过
        bad = tmp_path / "_trash" / "bad"
        bad.mkdir()
        (bad / "manifest.json").write_text("{bad", encoding="utf-8")
        (tmp_path / "_trash" / "stray_file").write_text("x", encoding="utf-8")
        items = m.list()
        assert [x["id"] for x in items] == [t2, t1]
        old = next(x for x in items if x["id"] == t1)
        assert old["age_days"] > 100 and old["days_left"] == 0
        new = next(x for x in items if x["id"] == t2)
        assert new["days_left"] > 0
        assert m.get(t2)["id"] == t2 and m.get("nope") is None
        st = m.stats()
        assert st["count"] == 2 and st["keep_days"] == 7 and st["restorable"] == 2

    def test_purge_purge_expired_clear(self, tmp_path, monkeypatch):
        m = trash_mod.TrashManager(tmp_path / "_trash", keep_days=7)
        f = tmp_path / "a.txt"
        f.write_bytes(b"x" * 1024)
        tid = m.move([f])
        assert m.purge("nope") == (False, "条目不存在")
        ok, msg = m.purge(tid)
        assert ok is True and msg == "已永久删除" and not (tmp_path / "_trash" / tid).exists()

        # 过期清理：一条老的 + 一条新的
        f_old = tmp_path / "old.txt"
        f_old.write_bytes(b"o" * 2048)
        t_old = m.move([f_old])
        p_old = tmp_path / "_trash" / t_old / "manifest.json"
        d = json.loads(p_old.read_text(encoding="utf-8"))
        d["ts"] = "2000-01-01T00:00:00"
        p_old.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        f_new = tmp_path / "new.txt"
        f_new.write_bytes(b"n")
        t_new = m.move([f_new])
        res = m.purge_expired()
        assert res["purged"] == 1 and res["freed_mb"] >= 0
        assert not (tmp_path / "_trash" / t_old).exists() and (tmp_path / "_trash" / t_new).exists()

        # clear：全部清空（非目录文件忽略）
        (tmp_path / "_trash" / "stray.txt").write_text("x", encoding="utf-8")
        res2 = m.clear()
        assert res2["purged"] == 1
        assert (tmp_path / "_trash" / "stray.txt").exists()
        assert m.list() == []

    def test_purge_expired_errors_ignored(self, tmp_path):
        m = trash_mod.TrashManager(tmp_path / "_trash")
        bad = tmp_path / "_trash" / "bad"
        bad.mkdir(parents=True)
        (bad / "manifest.json").write_text("{bad", encoding="utf-8")
        (tmp_path / "_trash" / "stray").write_text("x", encoding="utf-8")
        assert m.purge_expired() == {"purged": 0, "freed_mb": 0}

    def test_make_trash_from_config(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path, raising=False)
        monkeypatch.setattr(config, "TRASH_KEEP_DAYS", 3, raising=False)
        t = trash_mod.make_trash()
        assert t.trash_dir == tmp_path / "_trash" and t.keep_days == 3


# --------------------------------------------------------------------------- vector_mem
class TestCosine:
    def test_cosine_cases(self):
        assert _cosine([], [1]) == 0.0
        assert _cosine([1], [1, 2]) == 0.0
        assert _cosine([0, 0], [1, 0]) == 0.0
        assert _cosine([1, 0], [1, 0]) == pytest.approx(1.0)
        assert _cosine([1, 0], [0, 1]) == pytest.approx(0.0)
        assert _cosine([1, 0], [-1, 0]) == pytest.approx(-1.0)
        assert _cosine([3, 4], [3, 4]) == pytest.approx(1.0)


class FakeEmbedder:
    def __init__(self, vectors):
        self.vectors = vectors
        self.calls = []
        self.fail = False

    def embed(self, texts):
        self.calls.append(texts)
        if self.fail:
            raise RuntimeError("embed boom")
        out = []
        for t in texts:
            for key, vec in self.vectors.items():
                if key in t:
                    out.append(vec)
                    break
            else:
                out.append([0.0, 0.0, 1.0])
        if not out:
            return SimpleNamespace(vectors=[])
        return SimpleNamespace(vectors=out)


class TestVectorMemory:
    def _vm(self, tmp_path, **kw):
        emb = FakeEmbedder({"林越": [1.0, 0.0, 0.0], "月白": [0.0, 1.0, 0.0],
                            "受伤": [0.99, 0.1, 0.0]})
        return VectorMemory(tmp_path / "proj", embedder=emb, **kw), emb

    def test_cosine_based_crud_and_stats(self, tmp_path):
        vm, emb = self._vm(tmp_path)
        assert vm.add("") == 0
        assert vm.add("   ") == 0
        assert vm.retrieve("") == []
        assert vm.is_duplicate("") is False
        id1 = vm.add("林越受伤了", kind="event", shot=3, chapter=1)
        id2 = vm.add("月白站在院门", kind="summary", shot=2, chapter=1)
        assert id1 > 0 and id2 > id1
        assert vm.stats() == {"total": 2, "by_kind": {"event": 1, "summary": 1}}
        assert [r["text"] for r in vm.get_shot_texts(3)] == ["林越受伤了"]
        assert vm.get_shot_texts(9) == []
        vm.clear()
        assert vm.stats()["total"] == 0

    def test_dedup_and_embedder_failures(self, tmp_path):
        vm, emb = self._vm(tmp_path)
        assert vm.add("林越受伤了") > 0
        assert vm.add("林越又受伤了") == 0            # 向量相同 → 去重
        assert vm.add("林越又受伤了", skip_dup=False) > 0
        assert vm.is_duplicate("林越随便什么") is True
        assert vm.is_duplicate("月白来了") is False
        assert vm.is_duplicate("林越", threshold=1.1) is False

        emb.fail = True
        assert vm.add("新的月白") == 0
        assert vm.retrieve("月白") == []
        assert vm.is_duplicate("月白") is False
        emb.fail = False
        assert emb.calls

        # 无 embedder / embed 返回空
        vm_none = VectorMemory(tmp_path / "n2", embedder=None)
        assert vm_none.add("x") == 0 and vm_none.retrieve("x") == []
        assert vm_none.is_duplicate("x") is False

    def test_add_many_and_retrieve_filters(self, tmp_path):
        vm, _ = self._vm(tmp_path)
        ids = vm.add_many([("林越受伤了", "event", 3), ["月白来了", "summary", 2],
                           ("林越走路",), "无类型"])
        assert len(ids) == 4 and ids[0] > 0 and ids[1] > 0 and ids[2] == 0 and ids[3] > 0  # 林越走路 被去重
        rows = vm.retrieve("林越受伤", k=10)
        assert rows and rows[0]["text"] == "林越受伤了"
        assert rows[0]["score"] == pytest.approx(1.0, abs=1e-3) or rows[0]["score"] > 0.9
        # kinds 过滤
        only_sum = vm.retrieve("林越", kinds="summary", k=10)
        assert [r["text"] for r in only_sum] == ["月白来了"]
        assert [r["text"] for r in vm.retrieve("林越", kinds=["event"], k=10)] == ["林越受伤了"]
        assert [r["text"] for r in vm.retrieve("林越", kinds=[], k=10)]           # 空列表 = 不过滤
        # exclude_shots
        got = vm.retrieve("林越", k=10, exclude_shots=[3])
        assert all(r["shot"] != 3 for r in got) and got
        # min_sim 过滤（月白 vs 林越 cosine 0）
        assert vm.retrieve("林越", k=10, min_sim=0.5) and all(r["text"] != "月白来了" for r in vm.retrieve("林越", k=10, min_sim=0.5))
        assert vm.retrieve("林越", k=1)[0]["text"] == "林越受伤了"
        assert vm.retrieve("林越", k=0) == []

    def test_load_rows_skips_bad_vector(self, tmp_path):
        vm, _ = self._vm(tmp_path)
        vm.add("林越受伤了")
        with __import__("sqlite3").connect(str(vm.db_path)) as conn:
            conn.execute("INSERT INTO items(text, kind, shot, vector, created) VALUES (?,?,?,?,?)",
                         ("坏数据", "event", 1, "{not json", time.time()))
        rows = vm._load_rows()
        assert [r["text"] for r in rows] == ["林越受伤了"]
        assert vm.retrieve("林越", k=10)

    def test_sqlite_db_filename(self, tmp_path):
        vm = VectorMemory(tmp_path / "p", embedder=None, db_name="custom.db")
        assert (tmp_path / "p" / "custom.db").exists()
        assert vm.db_path.name == "custom.db"
