# -*- coding: utf-8 -*-
"""设置写回接口：两种请求体都要认（扁平 / {"values": {...}}）。

为什么单独测：
    前端 Settings.vue 一直发 {"values": {...}}，而后端早期只认扁平 payload，
    结果「点保存 → written 为空 → 配置没变」，表现为改完设置没反应。
    2026-12-09 想切 3D 实现（SCENE3D_PROVIDER）时才发现，锁一条用例防回归。
"""
import sys

import pytest

sys.stdout.reconfigure(encoding="utf-8")


@pytest.fixture()
def fake_env(tmp_path, monkeypatch):
    """把 config.ROOT 指到临时目录，避免测试改到真实 .env。"""
    from manju import config

    (tmp_path / ".env").write_text(
        "SCENE3D_PROVIDER=blender\n# 注释行不该被动\nIMAGE_PROVIDER=doubao\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "ROOT", str(tmp_path))
    monkeypatch.setattr(config, "SCENE3D_PROVIDER", "blender")
    return tmp_path


def test_settings_accepts_wrapped_values(fake_env):
    from manju.web.routers.system_ops import set_settings

    r = set_settings({"values": {"SCENE3D_PROVIDER": "placeholder"}})
    assert r["ok"] is True
    assert r["written"] == {"SCENE3D_PROVIDER": "placeholder"}
    text = (fake_env / ".env").read_text(encoding="utf-8")
    assert "SCENE3D_PROVIDER=placeholder" in text
    assert "# 注释行不该被动" in text  # 未知行/注释必须保留


def test_settings_accepts_flat_payload(fake_env):
    from manju.web.routers.system_ops import set_settings

    r = set_settings({"IMAGE_PROVIDER": "comfyui"})
    assert r["written"] == {"IMAGE_PROVIDER": "comfyui"}
    text = (fake_env / ".env").read_text(encoding="utf-8")
    assert "IMAGE_PROVIDER=comfyui" in text


def test_settings_ignores_unknown_keys(fake_env):
    from manju.web.routers.system_ops import set_settings

    r = set_settings({"values": {"NOT_A_REAL_KEY": "1"}})
    assert r["written"] == {}
