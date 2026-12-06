# -*- coding: utf-8 -*-
"""原子写必须保住原文件的 ACL（防止有人「优化」掉 _copy_acl）。

为什么这条测试值得单独存在：
    2026-12-06 实测：跑一次一键回归（内部 POST /api/settings 重写 .env），
    .env 的 ACL 从「仅当前用户可读」悄悄变回「Authenticated Users 可写」。
    原因是原子写 = 写 tmp → rename，rename 后目标文件是新建的，ACL 按目录继承。

    修法是 atomic_write_bytes 里替换前 `_copy_acl(target, tmp)`。
    这行代码看起来「多余」（大多数人不会想到 rename 会丢 ACL），
    最容易被后来的人当死代码删掉 —— 所以用测试钉住。

只在 Windows 上跑（Get-Acl/Set-Acl 是 Windows 语义）。
"""
import os
import subprocess

import pytest

from manju.core import atomic

pytestmark = pytest.mark.skipif(os.name != "nt", reason="ACL 语义仅 Windows")


def _icacls(path):
    r = subprocess.run(["icacls", str(path)], capture_output=True)
    return (r.stdout or b"").decode("gbk", "replace")


def _tighten(path):
    """去掉继承，只留当前用户 + SYSTEM + Administrators。"""
    user = os.environ["USERNAME"]
    subprocess.run(["icacls", str(path), "/inheritance:r",
                    "/grant:r", "%s:F" % user,
                    "/grant:r", "SYSTEM:F",
                    "/grant:r", "Administrators:F"], capture_output=True)


def _is_tight(path) -> bool:
    """「收紧」的判据：ACL 里没有 (I) 继承项。

    为什么用 (I) 而不是「有没有 Authenticated Users」：
        实测过 —— rename 之后新文件的 ACL 继承自**目录**，
        而临时目录的目录 ACL 恰好不含 Users/Authenticated Users，
        只有 SYSTEM/Administrators/OWNER RIGHTS 的继承项。
        所以「按用户名单判断」会漏，必须看有没有继承标记 (I)。
    """
    return "(I)" not in _icacls(path)


def test_atomic_write_preserves_acl(tmp_path):
    """覆盖一个已收紧 ACL 的文件后，ACL 不能变松。"""
    target = tmp_path / ".env"
    target.write_text("SECRET=1\n", encoding="utf-8")
    _tighten(target)
    assert _is_tight(target), "前置条件失败：文件没能收紧（可能是权限不够）"

    atomic.atomic_write_text(target, "SECRET=2\n")

    assert target.read_text(encoding="utf-8") == "SECRET=2\n"
    assert _is_tight(target), (
        "原子写把 ACL 弄丢了：rename 之后新文件按目录继承，"
        "原来收紧的权限被覆盖。检查 atomic._copy_acl 是否还在被调用")


def test_atomic_write_new_file_still_works(tmp_path):
    """目标不存在时（第一次写）不该报错 —— _copy_acl 要有存在性保护。"""
    target = tmp_path / "new.env"
    atomic.atomic_write_text(target, "A=1\n")
    assert target.read_text(encoding="utf-8") == "A=1\n"


def test_atomic_write_keeps_content_and_no_tmp_left(tmp_path):
    """正常写入：内容对、没有残留 .tmp（顺手确认没被 ACL 逻辑搅乱）。"""
    target = tmp_path / "cfg.json"
    atomic.atomic_write_text(target, '{"a": 1}')
    atomic.atomic_write_text(target, '{"a": 2}')
    assert target.read_text(encoding="utf-8") == '{"a": 2}'
    assert not list(tmp_path.glob("*.tmp"))
