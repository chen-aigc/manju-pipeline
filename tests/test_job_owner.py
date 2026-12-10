# -*- coding: utf-8 -*-
"""任务归属（owner）的测试：字段落盘、取消权限。

为什么要测：
    归属校验写错会变成「谁都能取消别人的任务」——那等于没有权限控制；
    反过来写太严（自己都取消不了）也会让人以为系统坏了。
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def _job(owner="小王"):
    from manju.web.jobs import Job

    j = Job("测试项目", [1])
    j.owner = owner
    return j


def _req(name="小王", role="operator"):
    return SimpleNamespace(state=SimpleNamespace(user={"name": name, "role": role,
                                                       "display": name}))


def test_job_owner_serialized():
    j = _job("小王")
    assert j.to_dict()["owner"] == "小王"


def test_job_default_owner_empty():
    from manju.web.jobs import Job

    assert Job("p", [1]).owner == ""


def test_owner_guard_allows_self(monkeypatch):
    from manju.web.routers import jobs as jr

    monkeypatch.setattr("manju.core.auth.auth.enabled", lambda: True)
    assert jr._owner_guard(_job("小王"), _req("小王", "operator")) is True


def test_owner_guard_blocks_other_operator(monkeypatch):
    from manju.web.routers import jobs as jr

    monkeypatch.setattr("manju.core.auth.auth.enabled", lambda: True)
    with pytest.raises(Exception) as exc:
        jr._owner_guard(_job("小王"), _req("小李", "operator"))
    assert "403" in str(exc.value) or "只能取消自己的任务" in str(exc.value)


def test_owner_guard_allows_admin(monkeypatch):
    from manju.web.routers import jobs as jr

    monkeypatch.setattr("manju.core.auth.auth.enabled", lambda: True)
    assert jr._owner_guard(_job("小王"), _req("管理员", "admin")) is True


def test_owner_guard_no_auth_mode(monkeypatch):
    """鉴权关闭（单机）时不限制 —— 只有一个人用，限制没意义。"""
    from manju.web.routers import jobs as jr

    monkeypatch.setattr("manju.core.auth.auth.enabled", lambda: False)
    assert jr._owner_guard(_job("别人"), _req("我", "viewer")) is True


def test_owner_guard_allows_legacy_job_without_owner(monkeypatch):
    """老任务没有 owner 字段，不能因此谁都取消不了。"""
    from manju.web.routers import jobs as jr

    monkeypatch.setattr("manju.core.auth.auth.enabled", lambda: True)
    assert jr._owner_guard(_job(""), _req("小李", "operator")) is True
