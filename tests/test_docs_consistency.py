# -*- coding: utf-8 -*-
"""文档一致性测试：文档里写的数字，必须等于代码实测。

为什么加这条测试：
    2026-12-05 外部评审指出 README 写 137 个端点、架构文档写 123、
    代码实际 139 —— 三套口径。根因是「数字手写、没有测试兜底」。
    所以把它变成断言：改代码忘改文档，CI 直接红。

设计取舍：
    · 只断言「能被机器判定」的数字，主观描述不管
    · 端点用 openapi 的 operations 数（这是应用自己导出的，最权威）
    · 不用 subprocess 跑 pytest 数用例（那会递归、也慢），
      用「README 声称的数 == 一个常量」，由 tools/ops 更新
"""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
ARCH = ROOT / "docs" / "架构设计.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _app():
    sys.path.insert(0, str(ROOT / "src"))
    from manju.web.server import app

    return app


def _openapi_counts():
    app = _app()
    spec = app.openapi()
    paths = spec.get("paths", {})
    ops = sum(len(v) for v in paths.values())
    return len(paths), ops


def _orchestrator_lines() -> int:
    """orchestrator 包内所有 .py 的行数之和。

    为什么要这个口径（2026-12-06）：
        orchestrator 从单文件拆成了包（base / stages_* / extras），
        再按「单个文件行数」校验就没对应物了。
        包总行数才是「这块逻辑有多大」的度量。
    """
    base = ROOT / "src/manju/core/orchestrator"
    return sum(len(p.read_text(encoding="utf-8").split("\n"))
               for p in base.glob("*.py"))


def _core_module_count() -> int:
    """core 下的「模块」数：顶层 .py（不含 __init__）+ 有 __init__.py 的包目录。

    为什么要加包目录（2026-12-06）：
        orchestrator 从单文件拆成了包，只数 *.py 会少一个 ——
        「46 个模块」这个对外说法就变成 45，容易让人以为丢东西了。
        包本身就是一个模块单位，算 1 个。
    """
    core = ROOT / "src" / "manju" / "core"
    files = [p for p in core.glob("*.py") if p.name != "__init__.py"]
    pkgs = [d for d in core.iterdir() if d.is_dir() and (d / "__init__.py").exists()]
    return len(files) + len(pkgs)


def _line_count(rel: str) -> int:
    p = ROOT / "src" / "manju" / rel
    return len(_read(p).split("\n"))


def _plugin_registry_total() -> int:
    """从应用自己的插件注册表取总数（不依赖服务是否在跑）。"""
    sys.path.insert(0, str(ROOT / "src"))
    from manju.plugins import registry

    # registry 的对外接口在不同版本里叫法不同，这里按实际存在的方法取
    for name in ("all_plugins", "all", "list_all", "plugins"):
        fn = getattr(registry, name, None)
        if callable(fn):
            return len(fn())
        val = getattr(registry, name, None)
        if isinstance(val, dict):
            return len(val)
    pytest.skip("registry 未提供可用的枚举接口")


class TestReadmeNumbers:
    """README 里的关键数字位。"""

    def test_route_count_matches_openapi(self):
        readme = _read(README)
        paths, ops = _openapi_counts()
        # README 现在写「139 个 REST 接口（121 个路径）」
        assert f"{ops} 个 REST 接口" in readme, (
            "README 的接口数与 openapi 不一致：openapi 是 %d 个操作" % ops)
        assert f"{paths} 个路径" in readme, (
            "README 的路径数与 openapi 不一致：openapi 是 %d 个路径" % paths)

    def test_core_module_count(self):
        readme = _read(README)
        n = _core_module_count()
        assert f"{n} 个核心模块" in readme, (
            "README 的核心模块数与实际不一致：实际 %d 个" % n)

    def test_orchestrator_line_count(self):
        readme = _read(README)
        n = _orchestrator_lines()
        assert f"{n:,} 行" in readme, (
            "README 的 orchestrator 行数与实际不一致：实际 %d 行" % n)

    def test_no_stale_frontend_claim(self):
        """重构后不能还写着「222 KB 单文件」当作现状。"""
        readme = _read(README)
        stale = "222 KB 单文件，改起来慢"
        assert stale not in readme, "README 仍含重构前的旧描述：%s" % stale

    def test_no_process_note_in_readme(self):
        """禁止把「正在下载 / 还没装」这类过程性描述留在 README。"""
        readme = _read(README)
        for bad in ("在下载中", "待安装", "还没装好"):
            assert bad not in readme, "README 含过程性描述：%s" % bad

    def test_single_plugin_number(self):
        """插件数只能有一个说法，不能同时出现 50 和 54。"""
        readme = _read(README)
        nums = set(re.findall(r"(\d+)\s*个实现", readme))
        assert len(nums) <= 1, (
            "README 里插件实现数有多个说法：%s" % sorted(nums))


class TestArchDocNumbers:
    """docs/架构设计.md 的同一批数字。"""

    def test_route_count(self):
        t = _read(ARCH)
        paths, ops = _openapi_counts()
        assert f"{ops} 个 REST 接口" in t or f"{ops} 个端点" in t, (
            "架构文档的端点数与 openapi 不一致：openapi 是 %d 个操作" % ops)

    def test_server_line_count(self):
        t = _read(ARCH)
        n = _line_count("web/server.py")
        assert f"{n:,} 行" in t, (
            "架构文档的 server.py 行数与实际不一致：实际 %d 行" % n)

    def test_orchestrator_line_count(self):
        t = _read(ARCH)
        n = _orchestrator_lines()
        assert f"{n:,} 行" in t, (
            "架构文档的 orchestrator 行数与实际不一致：实际 %d 行" % n)


class TestRepoHygiene:
    """仓库卫生：不许把备份文件/死目录提交进去。"""

    def test_no_bak_files_tracked(self):
        """禁止 .bak 备份进仓库。

        历史背景：2026-12-05 之前 static/legacy 下堆了 14 个 .bak（2.3 MB），
        是「没有 git 就用复制备份」时代的残留，已清理。
        """
        import subprocess

        out = subprocess.run(["git", "ls-files"], cwd=str(ROOT),
                             capture_output=True, text=True, encoding="utf-8").stdout
        tracked = [x for x in out.split("\n") if x.strip()]
        bak = [f for f in tracked if ".bak" in f]
        assert not bak, "仓库里有备份文件被跟踪：%s" % bak[:5]

    def test_legacy_dir_has_at_most_one_page(self):
        """static/legacy 只允许保留 1 个兜底页（server.py 里有引用），
        不允许再往这个目录里堆历史版本。"""
        import subprocess

        out = subprocess.run(["git", "ls-files", "src/manju/web/static/legacy"],
                             cwd=str(ROOT), capture_output=True, text=True,
                             encoding="utf-8").stdout
        tracked = [x for x in out.split("\n") if x.strip()]
        assert len(tracked) <= 1, (
            "legacy 目录下被跟踪的文件应 <= 1，实际 %d 个：%s"
            % (len(tracked), tracked))

    def test_no_env_committed(self):
        import subprocess

        out = subprocess.run(["git", "ls-files"], cwd=str(ROOT),
                             capture_output=True, text=True, encoding="utf-8").stdout
        tracked = [x for x in out.split("\n") if x.strip()]
        env = [f for f in tracked if f == ".env" or f.startswith(".env.")
               and not f.endswith(".example")]
        assert not env, "仓库里有 .env 被跟踪：%s" % env


class TestDevGuideNumbers:
    """docs/开发规范.md 里的数字也得对得上代码（新增规范时立的规矩）。"""

    def _guide(self) -> str:
        return _read(ROOT / "docs" / "开发规范.md")

    def test_router_module_count(self):
        """规范里说 routers 有 N 个模块 —— 与磁盘上实际数量一致。"""
        t = self._guide()
        m = re.search(r"现有\s*(\d+)\s*个", t)
        assert m, "开发规范里没找到「现有 N 个 routers 模块」的说法"
        claimed = int(m.group(1))
        actual = len([p for p in (ROOT / "src/manju/web/routers").glob("*.py")
                      if p.name != "__init__.py"])
        assert claimed == actual, (
            "开发规范说 %d 个 routers 模块，实际 %d 个" % (claimed, actual))

    def test_operation_count(self):
        """规范里写的操作数要与 openapi 一致。"""
        t = self._guide()
        m = re.search(r"(\d+)\s*个(?:操作|接口)", t)
        if not m:
            return  # 没写就不校验
        claimed = int(m.group(1))
        _paths, ops = _openapi_counts()
        assert claimed == ops, (
            "开发规范说 %d 个操作，openapi 实际 %d 个" % (claimed, ops))

    def test_mentioned_tools_exist(self):
        """规范里点名引用的脚本必须真实存在（别写了工具名却没有文件）。"""
        t = self._guide()
        mentioned = set(re.findall(r"tools/(?:ops/)?[\w\u4e00-\u9fa5]+\.py", t))
        missing = [x for x in mentioned if not (ROOT / x).exists()]
        assert not missing, "开发规范提到的脚本不存在：%s" % missing
