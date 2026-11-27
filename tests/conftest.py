# -*- coding: utf-8 -*-
"""pytest 公共配置。

为什么要这个文件：
    manju 装在 src/ 下（src layout），pytest 默认找不到。
    这里把 src/ 加进 sys.path，测试就能 import manju 了。

    另外提供几个 fixture：
        tmp_store   临时 JsonStore
        tmp_usage   临时的 usage.db（不碰真实账本）
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture
def tmp_store(tmp_path):
    """临时 JsonStore，用完自动删。"""
    from manju.core.store import JsonStore

    return JsonStore(tmp_path / "state.json",
                     default=lambda: {"n": 0, "items": []})


@pytest.fixture
def tmp_usage(tmp_path, monkeypatch):
    """临时 usage.db —— 绝不能碰 projects/.usage.db 里的真实账本。"""
    from manju.core import usage_db

    db = tmp_path / "test.usage.db"
    monkeypatch.setattr(usage_db, "_DB_PATH", db)
    monkeypatch.setattr(usage_db, "_CONN", None)
    # 清空上报队列，避免测试数据被后台线程发出去
    try:
        usage_db._QUEUE.clear()
    except Exception:  # noqa: BLE001
        pass
    yield db
    # 测试结束把连接关掉，否则 Windows 上删不掉临时目录
    try:
        if usage_db._CONN is not None:
            usage_db._CONN.close()
    except Exception:  # noqa: BLE001
        pass
    monkeypatch.setattr(usage_db, "_CONN", None)


@pytest.fixture
def tmp_root(tmp_path, monkeypatch):
    """临时项目根目录（备份、代码快照这些要用）。"""
    from manju import config

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path / "projects")
    (tmp_path / "projects").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src").mkdir(parents=True, exist_ok=True)
    return tmp_path
