# -*- coding: utf-8 -*-
"""数据备份：账本 + 关键 JSON 配置，自动保留最近 N 份。

为什么要用 sqlite3 的 backup() 而不是直接复制文件：
    usage.db 跑在 WAL 模式下，数据分三处：.usage.db / .usage.db-wal /
    .usage.db-shm。直接 copy 主文件会拿到「事务中间态」，
    轻则丢最近几条记录，重则备份库打不开。
    Connection.backup() 是 SQLite 官方给的热备接口，会自己处理这些。

备份哪些：
    · projects/.usage.db          账本（最重要）
    · projects/_jobs.json         任务记录
    · projects/_users.json        用户
    · projects/_spend.json        旧账本（已停止写入，留作历史）
    · projects/_alerts.json       告警
    · projects/_rollback_policy.json

    项目产物（图片/视频）不备份 —— 太大，而且丢了可以重跑。
    需要整项目备份请手动用 tools/ 里的脚本。

保留策略：
    默认留最近 7 份，超出的按时间删掉最旧的。
"""
import json
import shutil
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

from .. import config

_LOCK = threading.Lock()

# 备份放这里
BACKUP_ROOT = Path(config.ROOT) / "_backup" / "db"

# 要备份的小文件（相对 projects 目录）
JSON_FILES = (
    "_jobs.json",
    "_users.json",
    "_spend.json",
    "_alerts.json",
    "_rollback_policy.json",
)

KEEP = 7

# 代码快照单独一个目录，和数据库备份分开
SRC_ROOT = BACKUP_ROOT.parent / "src"
SRC_KEEP = 5


def _unique_dir(root: Path, ts: str) -> Path:
    """在 root 下拿一个不冲突的目录名：ts、ts_1、ts_2……

    为什么需要：
        时间戳精度只到秒。同秒内做两次快照（比如「回滚前先存一份」再
        「真的回滚」）会拿到同一个目录名，后一次把前一次覆盖掉。
        实测这会让我回滚时恢复成刚存进去的坏代码。
    """
    candidate = root / ts
    i = 1
    while candidate.exists():
        candidate = root / ("%s_%d" % (ts, i))
        i += 1
    return candidate


def backup_dir_for(when: time.struct_time | None = None) -> Path:
    """生成一次备份的目标目录 _backup/db/20261127_053000/"""
    ts = time.strftime("%Y%m%d_%H%M%S", when or time.localtime())
    return _unique_dir(BACKUP_ROOT, ts)


def _backup_sqlite(src: Path, dst: Path) -> bool:
    """用 SQLite 官方 backup API 热备一个库。"""
    try:
        if not src.exists():
            return False
        dst.parent.mkdir(parents=True, exist_ok=True)
        s = sqlite3.connect(str(src), timeout=30)
        try:
            d = sqlite3.connect(str(dst))
            try:
                s.backup(d)
                # 校验：备份库能读、表还在
                n = d.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
                ).fetchone()[0]
                if n <= 0:
                    return False
            finally:
                d.close()
        finally:
            s.close()
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[备份] 账本备份失败：{exc!r}")
        return False


def backup_now(tag: str = "auto") -> Dict[str, Any]:
    """立刻做一次备份。返回 {ok, dir, files, bytes}。"""
    with _LOCK:
        target = backup_dir_for()
        target.mkdir(parents=True, exist_ok=True)

        projects = Path(config.PROJECTS_DIR)
        done: List[str] = []
        total = 0

        # 1. 账本
        db = projects / ".usage.db"
        if _backup_sqlite(db, target / "usage.db"):
            done.append("usage.db")
            total += (target / "usage.db").stat().st_size

        # 2. 小 JSON
        for name in JSON_FILES:
            src = projects / name
            if not src.exists():
                continue
            try:
                shutil.copy2(str(src), str(target / name))
                done.append(name)
                total += (target / name).stat().st_size
            except Exception as exc:  # noqa: BLE001
                print(f"[备份] {name} 复制失败：{exc!r}")

        # 3. 写个清单，方便以后看这次备份是什么时候、为什么做的
        try:
            (target / "_manifest.json").write_text(
                json.dumps({
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "tag": tag,
                    "files": done,
                    "bytes": total,
                }, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

        # 4. 清旧备份
        pruned = prune()
        return {"ok": True, "dir": str(target), "files": done,
                "bytes": total, "pruned": pruned}


def prune(keep: int = KEEP) -> int:
    """只保留最近 keep 份，返回删掉的数量。"""
    try:
        if not BACKUP_ROOT.exists():
            return 0
        dirs = sorted([d for d in BACKUP_ROOT.iterdir() if d.is_dir()],
                      key=lambda d: d.name)
        excess = dirs[:-keep] if len(dirs) > keep else []
        for d in excess:
            shutil.rmtree(str(d), ignore_errors=True)
        return len(excess)
    except Exception:  # noqa: BLE001
        return 0


def list_backups() -> List[Dict[str, Any]]:
    """列出已有备份（新的在前）。"""
    out: List[Dict[str, Any]] = []
    try:
        if not BACKUP_ROOT.exists():
            return out
        for d in sorted([x for x in BACKUP_ROOT.iterdir() if x.is_dir()],
                        key=lambda x: x.name, reverse=True):
            mf = d / "_manifest.json"
            meta = {}
            if mf.exists():
                try:
                    meta = json.loads(mf.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    meta = {}
            size = sum(f.stat().st_size for f in d.glob("*") if f.is_file())
            out.append({
                "name": d.name,
                "path": str(d),
                "files": meta.get("files") or [],
                "bytes": size,
                "created_at": meta.get("created_at") or "",
                "tag": meta.get("tag") or "",
            })
    except Exception:  # noqa: BLE001
        pass
    return out


# ============================================================
# 代码快照与回滚
# ============================================================

def _src_files(src_dir: Path) -> list:
    """列出源码文件（跳过 __pycache__）。"""
    return [f for f in src_dir.rglob("*")
            if f.is_file() and "__pycache__" not in str(f)]


def backup_src(tag: str = "manual") -> Dict[str, Any]:
    """把 src/ 整个快照一份。返回 {ok, dir, files, bytes}。"""
    with _LOCK:
        src = Path(config.ROOT) / "src"
        if not src.exists():
            return {"ok": False, "error": "src 目录不存在"}

        ts = time.strftime("%Y%m%d_%H%M%S")
        target = _unique_dir(SRC_ROOT, ts)
        target.mkdir(parents=True, exist_ok=True)

        files = 0
        total = 0
        try:
            for f in _src_files(src):
                rel = f.relative_to(src)
                dst = target / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(f), str(dst))
                files += 1
                total += f.stat().st_size
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": repr(exc)[:200]}

        # 校验：必须能数出 .py 文件，否则说明复制不完整
        py_count = len(list(target.rglob("*.py")))
        if py_count <= 0:
            return {"ok": False, "error": "快照里没有 .py 文件，复制失败"}

        try:
            (target / "_manifest.json").write_text(
                json.dumps({
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "tag": tag,
                    "files": files,
                    "py_files": py_count,
                    "bytes": total,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

        pruned = prune_src()
        return {"ok": True, "dir": str(target), "files": files,
                "py_files": py_count, "bytes": total, "pruned": pruned}


def prune_src(keep: int = SRC_KEEP) -> int:
    """代码快照只留最近 keep 份。"""
    try:
        if not SRC_ROOT.exists():
            return 0
        dirs = sorted([d for d in SRC_ROOT.iterdir() if d.is_dir()],
                      key=lambda d: d.name)
        excess = dirs[:-keep] if len(dirs) > keep else []
        for d in excess:
            shutil.rmtree(str(d), ignore_errors=True)
        return len(excess)
    except Exception:  # noqa: BLE001
        return 0


def list_src_backups() -> List[Dict[str, Any]]:
    """列出代码快照（新的在前）。"""
    out: List[Dict[str, Any]] = []
    try:
        if not SRC_ROOT.exists():
            return out
        for d in sorted([x for x in SRC_ROOT.iterdir() if x.is_dir()],
                        key=lambda x: x.name, reverse=True):
            mf = d / "_manifest.json"
            meta = {}
            if mf.exists():
                try:
                    meta = json.loads(mf.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    meta = {}
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            py = len(list(d.rglob("*.py")))
            out.append({
                "name": d.name,
                "path": str(d),
                "py_files": py,
                "bytes": size,
                "created_at": meta.get("created_at") or "",
                "tag": meta.get("tag") or "",
            })
    except Exception:  # noqa: BLE001
        pass
    return out


def service_running() -> bool:
    """粗略判断服务在不在跑（回滚前必须停下它）。"""
    try:
        import urllib.request
        with urllib.request.urlopen("http://127.0.0.1:8501/api/health",
                                    timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def restore_src(name: str, force: bool = False) -> Dict[str, Any]:
    """把 src/ 回滚到指定快照。

    安全步骤：
        1. 服务在跑就拒绝（除非 force）—— 代码被占用，改了也不生效
        2. 先把当前 src 快照一份（回滚错了还能再退回来）
        3. 删除 src/manju（只删包目录，不用动整个 src）
        4. 从快照复制回来
        5. 编译检查，报告语法是否 OK
    """
    src_root = Path(config.ROOT) / "src"
    snap = SRC_ROOT / name

    if not snap.exists():
        return {"ok": False, "error": "快照不存在：%s" % name}

    py_count = len(list(snap.rglob("*.py")))
    if py_count <= 0:
        return {"ok": False, "error": "快照里没有 .py 文件，可能已损坏"}

    if not force and service_running():
        return {"ok": False,
                "error": "服务在跑（8501 有响应）。先停掉再回滚，否则改了不生效"}

    # 回滚前先快照当前状态
    pre = backup_src(tag="before-restore-%s" % name)
    if not pre.get("ok"):
        return {"ok": False, "error": "回滚前的安全快照失败：%s"
                % pre.get("error")}

    pkg = src_root / "manju"
    try:
        if pkg.exists():
            shutil.rmtree(str(pkg))
        shutil.copytree(str(snap / "manju"), str(pkg))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "复制失败：%r（回滚前快照在 %s）"
                % (exc, pre.get("dir"))}

    # 编译检查
    import py_compile
    bad = []
    for f in pkg.rglob("*.py"):
        if "__pycache__" in str(f):
            continue
        try:
            py_compile.compile(str(f), doraise=True)
        except Exception:  # noqa: BLE001
            bad.append(str(f.relative_to(pkg)))

    return {
        "ok": True,
        "restored": name,
        "py_files": py_count,
        "safety_snapshot": pre.get("dir"),
        "compile_errors": bad,
        "note": "编译错误 %d 个" % len(bad) if bad else "编译全部通过",
    }


def auto_backup() -> Dict[str, Any] | None:
    """启动时调用：今天还没备份过就补一次。"""
    try:
        today = time.strftime("%Y%m%d")
        if BACKUP_ROOT.exists():
            for d in BACKUP_ROOT.iterdir():
                if d.is_dir() and d.name.startswith(today):
                    return None          # 今天已经有了
        print("[备份] 今天还没有备份，自动做一次…")
        r = backup_now(tag="startup")
        if r.get("ok"):
            print("[备份] 完成：%s（%s，%.1f KB）"
                  % (r["dir"], ", ".join(r["files"]),
                     r["bytes"] / 1024))
        return r
    except Exception as exc:  # noqa: BLE001
        print(f"[备份] 自动备份失败：{exc!r}")
        return None


if __name__ == "__main__":
    # 命令行入口：
    #   python -m manju.core.backup              → 备份数据
    #   python -m manju.core.backup src          → 代码快照
    #   python -m manju.core.backup src-list     → 列代码快照
    #   python -m manju.core.backup src-restore <name> → 回滚代码
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    cmd = args[0] if args else ""

    if cmd == "src":
        r = backup_src(tag="cli")
    elif cmd == "src-list":
        r = {"count": len(list_src_backups()),
             "items": list_src_backups(),
             "root": str(SRC_ROOT), "keep": SRC_KEEP}
    elif cmd == "src-restore":
        if len(args) < 2:
            print("用法: python -m manju.core.backup src-restore <快照名>")
            sys.exit(1)
        r = restore_src(args[1], force="--force" in args)
    else:
        r = backup_now(tag="cli")
    print(json.dumps(r, ensure_ascii=False, indent=2))
