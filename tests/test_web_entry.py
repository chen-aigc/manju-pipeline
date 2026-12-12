# -*- coding: utf-8 -*-
"""首页入口行为：默认指向保真 Vue 版，MANJU_WEB_ENTRY=legacy 可回退。

为什么单独测：
    切换默认前端是「一行代码能把线上首页换掉」的操作，改错了所有人打不开。
    这里锁住三件事：
        ① 有 vue-legacy/index.html 时，/ 用 307 跳到它的静态地址
        ② 设了 MANJU_WEB_ENTRY=legacy 时，/ 直接返回旧前端 HTML（不跳转）
        ③ 没有 vue-legacy 产物时，退回 app/ 或 legacy/，不会 500
"""
import pytest
from fastapi.responses import HTMLResponse, RedirectResponse

from manju.web.routers import media


@pytest.fixture()
def static_dir(tmp_path, monkeypatch):
    """把 STATIC_DIR 指到临时目录，避免依赖仓库里真实的构建产物。"""
    monkeypatch.setattr(media, "STATIC_DIR", tmp_path)
    return tmp_path


def test_root_redirects_to_vue_legacy(static_dir, monkeypatch):
    (static_dir / "vue-legacy").mkdir()
    (static_dir / "vue-legacy" / "index.html").write_text("<html>v</html>", encoding="utf-8")
    (static_dir / "legacy").mkdir()
    (static_dir / "legacy" / "index.html").write_text("<html>old</html>", encoding="utf-8")
    monkeypatch.delenv("MANJU_WEB_ENTRY", raising=False)

    r = media.index()
    assert isinstance(r, RedirectResponse)
    assert r.status_code == 307
    assert r.headers["location"] == "/static/vue-legacy/index.html"


def test_root_rollback_with_env(static_dir, monkeypatch):
    (static_dir / "vue-legacy").mkdir()
    (static_dir / "vue-legacy" / "index.html").write_text("<html>v</html>", encoding="utf-8")
    (static_dir / "app").mkdir()
    (static_dir / "app" / "index.html").write_text("<html>app</html>", encoding="utf-8")
    monkeypatch.setenv("MANJU_WEB_ENTRY", "legacy")

    r = media.index()
    assert isinstance(r, HTMLResponse)
    assert "app" in r.body.decode("utf-8")


def test_root_falls_back_when_no_vue_build(static_dir, monkeypatch):
    (static_dir / "legacy").mkdir()
    (static_dir / "legacy" / "index.html").write_text("<html>old</html>", encoding="utf-8")
    monkeypatch.delenv("MANJU_WEB_ENTRY", raising=False)

    r = media.index()
    assert isinstance(r, HTMLResponse)
    assert "old" in r.body.decode("utf-8")
