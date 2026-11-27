# -*- coding: utf-8 -*-
"""废图标记（人工审核）的测试。

背景：
    自动检查只能抓「方差太低」「切头」这类明显问题。
    实测踩过两种它抓不到的：
        · 结构崩坏：IP-Adapter 权重过高时画面变双脸/涂抹块，
          方差和切头检测都判合格（6 个 seed 里有 1 张完全没脸，照样过关）
        · 细节漂移：同一角色发色从深青黑变亮青绿，技术上没毛病但观众看得出换人
    这两种只能靠人看，所以做了「人工过图」：标出废图，之后只重跑被标的镜。

这份测试盯三件事：
    1. 标记的增删改查对
    2. 真的落盘（新建实例能读到，防「只在内存里改了」的假成功）
    3. 并发不互相踩（多人/多标签页同时点）
"""
import json
import threading

import pytest

from manju.core.review import BadShots


@pytest.fixture()
def chapter_dir(tmp_path):
    """造一个空的章节目录（review 会自己建 manual_todo 子目录）。"""
    d = tmp_path / "chapter_001"
    d.mkdir()
    return d


class TestBadShotsBasic:
    def test_starts_empty(self, chapter_dir):
        bs = BadShots(chapter_dir)
        assert bs.all() == []
        assert bs.count() == 0
        assert bs.shots() == set()

    def test_mark_then_read(self, chapter_dir):
        bs = BadShots(chapter_dir)
        bs.mark(5, "脸崩了")
        items = bs.all()
        assert len(items) == 1
        assert items[0]["shot"] == 5
        assert items[0]["reason"] == "脸崩了"
        assert 5 in bs.shots()

    def test_mark_is_idempotent(self, chapter_dir):
        """同一镜标两次不该出现两条记录。"""
        bs = BadShots(chapter_dir)
        bs.mark(5, "第一次")
        bs.mark(5, "第二次")
        assert bs.count() == 1
        # 后一次的原因覆盖前一次
        assert bs.all()[0]["reason"] == "第二次"

    def test_unmark(self, chapter_dir):
        bs = BadShots(chapter_dir)
        bs.mark(5)
        bs.unmark(5)
        assert bs.count() == 0

    def test_unmark_missing_is_noop(self, chapter_dir):
        bs = BadShots(chapter_dir)
        bs.unmark(99)
        assert bs.count() == 0

    def test_toggle(self, chapter_dir):
        bs = BadShots(chapter_dir)
        marked, items = bs.toggle(7, "背景糊")
        assert marked is True
        assert len(items) == 1
        marked, items = bs.toggle(7)
        assert marked is False
        assert items == []

    def test_sorted_by_shot(self, chapter_dir):
        bs = BadShots(chapter_dir)
        for s in (9, 2, 30, 1):
            bs.mark(s)
        assert [x["shot"] for x in bs.all()] == [1, 2, 9, 30]

    def test_clear(self, chapter_dir):
        bs = BadShots(chapter_dir)
        bs.mark(1)
        bs.mark(2)
        bs.clear()
        assert bs.all() == []

    def test_reason_truncated(self, chapter_dir):
        """备注超长要截断，别把文件撑爆。"""
        bs = BadShots(chapter_dir)
        bs.mark(3, "长" * 500)
        assert len(bs.all()[0]["reason"]) <= 120


class TestBadShotsPersistence:
    def test_written_to_disk(self, chapter_dir):
        """关键回归：改了必须落盘。

        第一版 clear() 用 `dict(d, bad=[])` 返回新对象，
        而 JsonStore.update 只保存 fn 收到的那个对象，
        于是接口返回成功、文件却没变。这条测试专门盯这个。
        """
        bs = BadShots(chapter_dir)
        bs.mark(5, "脸崩了")

        path = chapter_dir / "manual_todo" / "bad_shots.json"
        assert path.exists()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["bad"][0]["shot"] == 5

        # 新建实例读，验证不是只在内存里
        assert BadShots(chapter_dir).count() == 1

    def test_clear_persists(self, chapter_dir):
        """clear() 之后新建实例也该读到空。"""
        bs = BadShots(chapter_dir)
        bs.mark(1)
        bs.clear()

        path = chapter_dir / "manual_todo" / "bad_shots.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["bad"] == []
        assert BadShots(chapter_dir).all() == []

    def test_corrupt_file_does_not_crash(self, chapter_dir):
        """标记文件被写坏时，审核页不该整个打不开。"""
        d = chapter_dir / "manual_todo"
        d.mkdir()
        (d / "bad_shots.json").write_text("{坏掉的 json", encoding="utf-8")
        assert BadShots(chapter_dir).all() == []

    def test_refuses_invalid_structure(self, chapter_dir):
        """结构不对的写入要被校验拦住。"""
        bs = BadShots(chapter_dir)
        ok, msg = bs.store._validate({"bad": "不是数组"})
        assert not ok
        ok, msg = bs.store._validate({"bad": [{"shot": 0}]})
        assert not ok

    def test_does_not_touch_pipeline_todos(self, chapter_dir):
        """人工标记不能碰管线自己的 todos.json。

        todos.json 是管线跑任务时写的（「视频没生成，降级静态图」），
        两个写者挤一个文件会互相覆盖，而且管线重跑一次会把人工标记冲掉。
        """
        d = chapter_dir / "manual_todo"
        d.mkdir()
        todos = d / "todos.json"
        original = [{"kind": "video", "shot": 1, "reason": "未生成"}]
        todos.write_text(json.dumps(original, ensure_ascii=False),
                         encoding="utf-8")

        bs = BadShots(chapter_dir)
        bs.mark(1, "脸崩")
        bs.clear()

        assert json.loads(todos.read_text(encoding="utf-8")) == original


class TestBadShotsConcurrency:
    def test_parallel_marks_no_loss(self, chapter_dir):
        """多个线程同时标不同镜，一条都不能丢。

        真实场景：一个人开两个标签页同时过图，或者两个人共用一台机器。
        JsonStore 有跨进程文件锁，这里验证线程并发下也成立。
        """
        errors = []

        def worker(shots):
            try:
                bs = BadShots(chapter_dir)
                for s in shots:
                    bs.mark(s, "并发")
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        # 镜号从 1 开始（0 不合法，会被校验拒掉 —— 这是对的）
        threads = [threading.Thread(target=worker,
                                    args=(range(i * 10 + 1, i * 10 + 11),))
                   for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, errors
        # 40 个镜号都该在
        shots = BadShots(chapter_dir).shots()
        assert shots == set(range(1, 41)), sorted(shots)
