# -*- coding: utf-8 -*-
"""一键回归：把所有能自动跑的验证脚本过一遍。

分三类：
    A. 静态检查（不依赖服务）——编译、导入、用法统计
    B. 接口检查（需要服务在跑）——安全测试、健康检查
    C. 功能检查（会花几毛钱或几秒）——狼人杀、成本格式化
    D. 数据库体检（MySQL 在跑才做）——安全 21 项 + 实例唯一性

不跑那些会真的出图/出视频的（太慢且费钱），它们属于人工验证。
"""
import ast
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
SRC = ROOT / "src"
BASE = "http://127.0.0.1:8501"

results = []


def run(name, cmd, cwd=None, timeout=180, env_extra=None):
    import os
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(SRC)
    if env_extra:
        env.update(env_extra)
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True,
                           text=True, timeout=timeout, env=env,
                           encoding="utf-8", errors="replace")
        ok = p.returncode == 0
        out = (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        ok = False
        out = "超时"
    except Exception as e:  # noqa: BLE001
        ok = False
        out = str(e)
    dt = time.time() - t0
    results.append((name, ok, dt, out))
    print("  %s %-34s %5.1fs %s"
          % ("✅" if ok else "❌", name, dt, "" if ok else out.strip()[:80]))
    return ok, out


print("=" * 74)
print("A. 静态检查")
print("=" * 74)

# A1: 全部编译
bad = []
for f in SRC.rglob("*.py"):
    if "__pycache__" in str(f):
        continue
    try:
        ast.parse(f.read_text(encoding="utf-8-sig"))
    except SyntaxError as e:
        bad.append((f.name, e))
results.append(("全量 AST 解析", not bad, 0.0,
                "\n".join("%s: %s" % b for b in bad)))
print("  %s %-34s        %s"
      % ("✅" if not bad else "❌", "全量 AST 解析",
         "" if not bad else bad[:3]))

# A2: 导入主模块
run("导入 server", [PY, "-c",
                   "from manju.web import server; print(len(server.app.routes))"])

# A3: 前端 import 检查
run("前端 import 一致性", [PY, "-X", "utf8", "tools/ops/检查前端import.py"])

# A4: 前端 JS 语法
js_dir = SRC / "manju" / "web" / "static" / "app" / "js"
node_bad = []
for f in js_dir.rglob("*.js"):
    p = subprocess.run(["node", "--check", str(f)],
                       capture_output=True, text=True)
    if p.returncode != 0:
        node_bad.append(f.name)
results.append(("前端 JS 语法", not node_bad, 0.0,
                "\n".join(node_bad)))
print("  %s %-34s        %s"
      % ("✅" if not node_bad else "❌", "前端 JS 语法",
         "" if not node_bad else node_bad))

print()
print("=" * 74)
print("B. 接口检查（需要服务在 http://127.0.0.1:8501）")
print("=" * 74)

# 服务是否在
alive = False
try:
    urllib.request.urlopen(BASE + "/api/health", timeout=5)
    alive = True
except Exception:  # noqa: BLE001
    pass

if not alive:
    print("  ⚠️ 服务没在跑，跳过接口检查")
else:
    for path in ("/api/health", "/api/stats", "/api/projects",
                 "/api/spend", "/api/settings", "/api/plugins",
                 "/api/resources", "/api/trash", "/api/usage/schema"
                 if False else "/api/capabilities"):
        try:
            r = urllib.request.urlopen(BASE + path, timeout=20)
            ok = r.status == 200
            body = r.read()
            print("  %s %-34s HTTP %d  %.1f KB"
                  % ("✅" if ok else "❌", path, r.status, len(body) / 1024))
            results.append((path, ok, 0.0, ""))
        except Exception as e:  # noqa: BLE001
            print("  ❌ %-34s %s" % (path, str(e)[:60]))
            results.append((path, False, 0.0, str(e)))

    # 安全测试
    run("安全测试（7 类漏洞）", [PY, "-X", "utf8", "tools/ops/安全测试.py"],
        timeout=300)

print()
print("=" * 74)
print("C. 功能检查")
print("=" * 74)

# C1: 成本格式化（最容易因为格式化改动出错的地方）
code = """
from manju.core.cost import fmt_yuan
cases = [(0,'0.0000'), (2000,'0.2000'), (40200,'4.0200'), (225,'0.0225'), (None,'未知')]
bad = []
for si, want in cases:
    got = fmt_yuan(si)
    if got != want:
        bad.append('%r -> %r want %r' % (si, got, want))
print('FAIL:' + ';'.join(bad) if bad else 'OK')
raise SystemExit(1 if bad else 0)
"""
run("成本格式化 5 用例", [PY, "-c", code])

# C2: 原子写 + 锁
code2 = """
from manju.core import atomic
from manju.core.lock import ProjectLock
import tempfile
from pathlib import Path
d = Path(tempfile.mkdtemp()); p = d/'x.json'
atomic.atomic_write_text(p, 'ok')
assert p.read_text() == 'ok'
lk = ProjectLock('测试项目')
assert repr(lk)
print('OK')
"""
run("原子写 + 锁", [PY, "-c", code2])

# C3: 狼人杀一局
run("狼人杀跑一局", [PY, "-X", "utf8", "-m", "manju.core.game.cli",
                    "--games", "1"], timeout=300)

# C4: LLM 真实调用
code4 = """
from manju import llm
msgs = [{'role': 'user', 'content': '只回复两个字：收到'}]
data, usage = llm.chat(msgs, max_tokens=50, json_mode=False)
print('OK', str(data)[:20], usage.get('total_tokens'))
"""
run("真实 LLM 调用", [PY, "-c", code4], timeout=120)

print()
print("=" * 74)
print("D. 数据库体检（MySQL 汇总库，未启用则跳过）")
print("=" * 74)


def _port_open(port=3306):
    """先探端口：没装 MySQL / 没启动时应该「跳过」，而不是让回归变红。

    单机模式本来就不需要 MySQL，把它当硬性检查会让别人的机器永远红。
    """
    import socket
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except Exception:  # noqa: BLE001
        return False
    finally:
        s.close()


if not _port_open(int(os.environ.get("DSH_REGRESSION_DB_PORT", "3306"))):
    print("  —  3306 没在监听，跳过数据库体检（单机模式不需要 MySQL）")
else:
    # D1: 安全体检 21 项（只读，不写库）
    run("MySQL 安全体检（21 项）",
        [PY, "-X", "utf8", str(ROOT / "tools" / "ops" / "MySQL体检报告.py")],
        timeout=180)
    # D2: 实例唯一性（多实例同时开同一 datadir 会写坏数据）
    #     用 --check：只报告不杀进程，避免回归脚本擅自动手
    run("MySQL 实例唯一",
        [PY, "-X", "utf8", str(ROOT / "tools" / "ops" / "清理多余mysqld进程.py"),
         "--check"],
        timeout=60)

print()
print("=" * 74)
print("清理测试残留")
print("=" * 74)


def _sweep_test_projects(rounds=6, gap=0.6):
    """删掉 projects/__* 这类测试项目目录。

    为什么必须在回归的最后（而不是在安全测试里）做一次：
        安全测试是打真实服务的，它提交的任务会被取消，但**取消是协作式的** ——
        客户端进程退出之后，服务里的流水线线程可能还要几百毫秒才真正结束，
        结束前会 mkdir + 写一次 state.json，把刚删掉的
        projects/__sec_test__ 又建回来。

        实测：只在安全测试自己的 finally 里删，跑完一键回归的 projects/
        里就永远多一个 __sec_test__，用户在项目列表里能看到这个鬼东西。

        所以这里等一会儿再扫，连续两轮都干净才算收工。
    """
    import shutil
    import time
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "projects"
    removed = 0
    quiet = 0
    for _ in range(rounds):
        hit = False
        if root.exists():
            for d in root.glob("__*"):
                if not d.is_dir():
                    continue
                try:
                    shutil.rmtree(str(d))
                    hit = True
                    removed += 1
                except Exception as exc:  # noqa: BLE001
                    print("   [!] 删不掉 %s: %r" % (d.name, exc))
        if hit:
            quiet = 0
        else:
            quiet += 1
            if quiet >= 2:
                break
        time.sleep(gap)
    return removed


_swept = _sweep_test_projects()
_left = []
try:
    from pathlib import Path as _P
    _root = _P(__file__).resolve().parent.parent / "projects"
    _left = [d.name for d in _root.glob("__*") if d.is_dir()]
except Exception:  # noqa: BLE001
    pass

if _left:
    print("   ❌ 还有残留：%s" % "、".join(_left))
else:
    print("   ✅ 无残留（本轮清理 %d 个目录）" % _swept)

print()
print("=" * 74)
print("汇总")
print("=" * 74)
ok_n = sum(1 for r in results if r[1])
print("  通过 %d / %d" % (ok_n, len(results)))
if ok_n < len(results):
    print()
    print("  失败项：")
    for name, ok, dt, out in results:
        if not ok:
            print("    ❌ %s" % name)
            if out:
                print("       %s" % out.strip()[:200])

sys.exit(0 if ok_n == len(results) else 1)
