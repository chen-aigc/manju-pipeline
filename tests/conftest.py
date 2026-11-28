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


@pytest.fixture(autouse=True)
def _isolate_alerts(tmp_path, monkeypatch):
    """每个测试都把全局告警管理器换到临时文件。

    为什么必须这么做（2026-11-28 发现的问题）：
        alerting.py 末尾有一句 `alerts = make_alerts()`，是**模块级单例**，
        路径在 import 那一刻就定死成 `<config.PROJECTS_DIR>/_alerts.json`。

        之后的测试即使 monkeypatch 了 config.PROJECTS_DIR 也没用 ——
        单例早就指着真实文件了。结果是：**每跑一次测试就往真实告警面板
        写几条测试告警**。实测累积到 500 条（正是建仓以来跑测试的次数），
        打开网页看到「【测试】这是一条测试告警」「磁盘剩余 9.9 GB」刷屏。

        所以这里在 conftest 里统一替换成临时文件，autouse 保证每个测试都生效，
        不需要各个测试文件自己记得去 patch。

    注意：server.py 和 orchestrator.py 里都是**函数内** import，
          调用时会重新读 alerting.alerts 这个模块属性，
          所以替换模块属性就够了，不用再去改它们内部的名字。
    """
    from manju.core import alerting

    mgr = alerting.AlertManager(tmp_path / "_alerts_isolated.json")
    monkeypatch.setattr(alerting, "alerts", mgr)
    yield mgr
    # 临时文件随 tmp_path 自动删除，这里不用收尾
