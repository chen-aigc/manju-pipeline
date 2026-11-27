# -*- coding: utf-8 -*-
"""废图标记：人工审核时把不合格的分镜图标出来。

为什么需要它
------------
管线自动检查只能抓「明显坏掉」的图（方差太低、切头）。
实测发现两类它抓不到的：

    1. 结构崩坏 —— IP-Adapter 权重过高时画面变成双脸/涂抹块，
       方差（check_image）和切头检测（head_is_cut）都判成合格。
       实测 6 个 seed 里有 1 张完全没有脸，照样过关。

    2. 细节漂移 —— 同一个角色，发色从深青黑变成亮青绿，
       五官比例变了。这类图「技术上没毛病」，但放到成片里观众一眼看出换人。

这两种只能靠人看。所以需要一个地方让人把废图标出来，
后续只重跑被标的那些镜，而不是整集重跑（整集重跑要花几十块）。

为什么单独存一个文件，不并进 manual_todo/todos.json
--------------------------------------------------
todos.json 是管线跑任务时自动写的（「视频没生成，降级成静态图」这类）。
如果人工标记也写进去，两个写者会在同一个文件上打架，
而且管线重跑一次会把人工标的东西冲掉。
所以人工标记单独放 bad_shots.json，读的时候两边合并展示。

存储格式
--------
    {
      "bad": [
        {"shot": 5, "reason": "脸崩了", "marked_at": "2026-11-27T23:20:00",
         "image": "images/shot_05.png"}
      ],
      "updated_at": "2026-11-27T23:20:00"
    }

并发安全
--------
用 core.store.JsonStore。它带跨进程文件锁 + 原子写，
接口可能被多个浏览器标签同时点（一个人开两个窗口，或者多人共用一台机器）。
"""
import datetime as _dt
from pathlib import Path

from .store import JsonStore

# 标记单独存，不碰 pipeline 写的 todos.json（见模块注释）
REVIEW_NAME = "bad_shots.json"


def _now():
    return _dt.datetime.now().isoformat(timespec="seconds")


def _default():
    return {"bad": [], "updated_at": ""}


def _validate(data):
    """保存前校验：结构不对就拒绝，避免把文件写坏。"""
    if not isinstance(data, dict):
        return False, "顶层必须是对象"
    bad = data.get("bad")
    if not isinstance(bad, list):
        return False, "bad 必须是数组"
    for item in bad:
        if not isinstance(item, dict):
            return False, "bad 里的元素必须是对象"
        shot = item.get("shot")
        if not isinstance(shot, int) or shot < 1:
            return False, "shot 必须是正整数"
    return True, ""


class BadShots:
    """一集的废图标记。

    用法：
        bs = BadShots(chapter_dir)
        bs.all()                 # 全部标记
        bs.mark(5, "脸崩")        # 标记第 5 镜
        bs.unmark(5)             # 取消
        bs.toggle(5, "脸崩")      # 有就取消、没有就标记（前端一次点击用这个）
        bs.clear()               # 清空
    """

    def __init__(self, chapter_dir):
        self.chapter_dir = Path(chapter_dir)
        self.dir = self.chapter_dir / "manual_todo"
        self.path = self.dir / REVIEW_NAME
        self.store = JsonStore(self.path, default=_default,
                               validate=_validate)

    # ---------------- 读 ----------------

    def all(self):
        """返回标记列表（按镜号排序）。文件坏了当作空，不让审核页整个打不开。"""
        try:
            data = self.store.load()
        except Exception:  # noqa: BLE001
            return []
        items = list((data or {}).get("bad") or [])
        items.sort(key=lambda x: x.get("shot", 0))
        return items

    def shots(self):
        """只返回镜号集合，方便前端做 O(1) 判断。"""
        return {int(x["shot"]) for x in self.all() if "shot" in x}

    def count(self):
        return len(self.all())

    # ---------------- 写 ----------------

    def _upsert(self, shot, reason, on):
        """在锁内做一次「标记或取消」，返回最新列表。"""
        shot = int(shot)

        def _fn(data):
            items = [x for x in (data.get("bad") or [])
                     if int(x.get("shot", 0)) != shot]
            if on:
                items.append({
                    "shot": shot,
                    # 原因裁到 120 字：手输的备注不该把文件撑爆
                    "reason": str(reason or "")[:120],
                    "marked_at": _now(),
                    "image": "images/shot_%02d.png" % shot,
                })
            data["bad"] = items
            data["updated_at"] = _now()
            return data

        ok, result = self.store.update(_fn)
        if not ok:
            # 锁超时或校验失败。抛出去让接口返回 500，
            # 别静默成功（踩过 update 静默不保存的坑）
            raise RuntimeError("保存废图标记失败：%r" % (result,))
        items = list(result.get("bad") or [])
        items.sort(key=lambda x: x.get("shot", 0))
        return items

    def mark(self, shot, reason=""):
        return self._upsert(shot, reason, True)

    def unmark(self, shot):
        return self._upsert(shot, "", False)

    def toggle(self, shot, reason=""):
        """有就取消，没有就标记。返回 (now_marked, 最新列表)。"""
        shot = int(shot)
        already = shot in self.shots()
        items = self.unmark(shot) if already else self.mark(shot, reason)
        return (not already), items

    def clear(self):
        # ⚠️ 必须原地改 data 再 return data，不能返回新 dict。
        # JsonStore.update 内部保存的是 self._data（fn 收到的那个对象），
        # 不看 fn 的返回值 —— 返回新对象等于什么都没写。
        # 这个坑第一次写的时候就踩了：clear() 接口返回成功，文件没变。
        def _fn(data):
            data["bad"] = []
            data["updated_at"] = _now()
            return data

        ok, result = self.store.update(_fn)
        if not ok:
            raise RuntimeError("清空废图标记失败：%r" % (result,))
        return []
