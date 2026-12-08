# -*- coding: utf-8 -*-
"""首页入口行为：默认走观感更好的 Element Plus 版，可切保真版 / 旧原生版。

为什么单独测：
    切换默认前端 = 一行代码决定所有人打开看到什么，改错了就打不开。
    这里锁住：
        ① 两套产物都在时，默认跳到 /static/vue/index.html（新设计版）
        ② MANJU_WEB_ENTRY=parity 时跳保真版 /static/vue-legacy/index.html
        ③ MANJU_WEB_ENTRY=legacy 时直接返回旧前端 HTML（不跳转）
        ④ 一套产物都没有时退回 app/ 或 legacy/，不 500
"""
import pytest
from fastapi.responses import HTMLResponse, RedirectResponse

from manju.web.routers import media


@pytest.fixture()
def static_dir(tmp_path, monkeypatch):
    """把 STATIC_DIR 指到临时目录，避免依赖仓库里真实的构建产物。"""
    monkeypatch.setattr(media, "STATIC_DIR", tmp_path)
    return tmp_path


def _make(static_dir, *dirs):
    for d in dirs:
        (static_dir / d).mkdir(parents=True, exist_ok=True)
        (static_dir / d / "index.html").write_text("<html>%s</html>" % d, encoding="utf-8")


@pytest.fixture(autouse=True)
def _clear_env(monkeypatch):
    """每个用例默认不设 MANJU_WEB_ENTRY，避免外部环境污染。"""
    monkeypatch.delenv("MANJU_WEB_ENTRY", raising=False)


def test_root_prefers_designed_vue(static_dir, monkeypatch):
    _make(static_dir, "vue", "vue-legacy", "legacy")
    r = media.index()
    assert isinstance(r, RedirectResponse)
    assert r.status_code == 307
    assert r.headers["location"] == "/static/vue/index.html"


def test_root_parity_switch(static_dir, monkeypatch):
    _make(static_dir, "vue", "vue-legacy")
    monkeypatch.setenv("MANJU_WEB_ENTRY", "parity")
    r = media.index()
    assert isinstance(r, RedirectResponse)
    assert r.headers["location"] == "/static/vue-legacy/index.html"


def test_root_rollback_to_classic(static_dir, monkeypatch):
    _make(static_dir, "vue", "vue-legacy", "app")
    monkeypatch.setenv("MANJU_WEB_ENTRY", "legacy")
    r = media.index()
    assert isinstance(r, HTMLResponse)
    assert "app" in r.body.decode("utf-8")


def test_root_falls_back_when_no_build(static_dir):
    _make(static_dir, "legacy")
    r = media.index()
    assert isinstance(r, HTMLResponse)
    assert "legacy" in r.body.decode("utf-8")
