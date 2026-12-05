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
def _isolate_data_dirs(tmp_path, monkeypatch):
    """每个测试都把数据目录指到临时目录（全局保险）。

    为什么需要一道全局的（2026-11-28）：
        各个测试文件自己写 fixture 的时候，只要漏掉一句
        monkeypatch.setattr(server, "PROJECTS", ...) 或者漏掉 config.PROJECTS_DIR，
        数据就会写进真实的 projects\\ 目录。实际后果：

            projects\\__api_test__\\          ← test_api 的任务测试漏出来的
            projects\\__detail_test__\\       ← test_manual_and_rest 漏出来的
            projects\\__sec_test__\\          ← tools/ops/安全测试.py 打真实服务漏出来的

        这些目录会一直堆着，用户在项目列表里看到一堆 __xxx__ 莫名其妙的东西。

    这道 fixture 是 autouse 的，等于给所有测试兜底：
    即使某个测试文件忘了自己隔离，也不会污染真实数据。
    测试文件里的 fixture 可以继续写（它们更精确），这里只是最后一道锁。
    """
    from manju import config

    # 注意：这里**不创建** projects/ 和 assets/ 目录，只把路径指过去。
    # 原因：有些测试自己会 mkdir(parents=True) 而不带 exist_ok，
    # 这里先创建就会让它们抛 FileExistsError（test_alerting_cli.py 就踩了）。
    # 需要目录存在的地方会自己建，不需要的地方保持不存在也符合真实情况
    # （server 里到处都有 PROJECTS.exists() 判断）。
    projects = tmp_path / "projects"
    assets = tmp_path / "assets"

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "ASSETS_DIR", assets)

    # server.py 里的 PROJECTS 是模块级常量，import 时就绑定了真实路径，
    # 必须单独 patch（这个坑注释在 test_api.py 顶部写过）。
    try:
        from manju.web import server as _srv
        monkeypatch.setattr(_srv, "PROJECTS", projects)
    except Exception:  # noqa: BLE001
        pass

    # 还有一层：server.py 第 39 行 `manager = JobManager(PROJECTS)`，
    # JobManager 在 __init__ 里把 projects_dir 存成实例属性，
    # 之后跑任务都用 self.projects_dir，跟 server.PROJECTS 已经没关系了。
    # 只 patch server.PROJECTS 的话，任务线程照样往**真实**目录写 ——
    # 实测症状：跑完 pytest，projects/ 下多出 __api_test__、__detail_test__。
    try:
        from manju.web import server as _srv
        mgr = getattr(_srv, "manager", None)
        if mgr is not None:
            monkeypatch.setattr(mgr, "projects_dir", projects, raising=False)
            monkeypatch.setattr(mgr, "_jobs_file", projects / "_jobs.json",
                                raising=False)
    except Exception:  # noqa: BLE001
        pass
    yield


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

@pytest.fixture(autouse=True)
def _disable_mysql_mirror(monkeypatch):
    """测试期间强制关掉 MySQL 镜像。

    为什么必须加（2026-12-06）：
        本机 .env 里 USAGE_MYSQL=1（这台是汇总中心），
        而 pytest 只把 SQLite 指到临时目录 —— 镜像仍然连真实 MySQL，
        跑一次测试就往总账里灌了 107 条假数据。
        这里显式关掉，保证测试永远只碰临时 SQLite。
    """
    from manju import config
    from manju.core import usage_db

    monkeypatch.setattr(config, "USAGE_MYSQL", False, raising=False)
    monkeypatch.setattr(usage_db, "_MYSQL_CONN", None, raising=False)
    monkeypatch.setattr(usage_db, "_MYSQL_FAILED", False, raising=False)
