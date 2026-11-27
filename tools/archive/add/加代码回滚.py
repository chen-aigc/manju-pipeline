# -*- coding: utf-8 -*-
"""给 backup.py 加「代码快照 + 回滚」。

场景：
    改代码改出问题了（语法错、逻辑错、跑不起来），想退回上一个能跑的状态。
    现在只能靠手动 Copy-Item，而且分不清哪份对应哪个改动。

设计：
    · 快照 = 把 src/ 整个复制到 _backup/src/YYYYMMDD_HHMMSS/
    · 保留最近 5 份（每份约 6 MB，5 份 30 MB，可接受）
    · 回滚前先把「当前状态」也快照一份 —— 万一回滚错了还能再退回来
    · 回滚后自动编译检查，编译不过就提示
    · 服务在跑时不允许回滚（代码被占用，改了也不生效）

用法：
    python -m manju.core.backup src          # 做一次代码快照
    python -m manju.core.backup src-list     # 列快照
    python -m manju.core.backup src-restore 20261126_193344   # 回滚
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\backup.py")
t = P.read_text(encoding="utf-8")

# ---------- 1. 加常量 ----------
OLD_CONST = '''KEEP = 7'''
NEW_CONST = '''KEEP = 7

# 代码快照单独一个目录，和数据库备份分开
SRC_ROOT = BACKUP_ROOT.parent / "src"
SRC_KEEP = 5'''

if "SRC_ROOT" not in t:
    t = t.replace(OLD_CONST, NEW_CONST, 1)
    print("  ✅ 加 SRC_ROOT / SRC_KEEP 常量")

# ---------- 2. 加快照/列表/回滚 ----------
ANCHOR = '''def auto_backup() -> Dict[str, Any] | None:'''

CODE_FUNCS = '''# ============================================================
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

        target = backup_dir_for()
        target = SRC_ROOT / target.name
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


def auto_backup() -> Dict[str, Any] | None:'''

if "def backup_src" not in t:
    t = t.replace(ANCHOR, CODE_FUNCS, 1)
    print("  ✅ 加 backup_src / list_src_backups / restore_src")

# ---------- 3. 命令行入口 ----------
OLD_MAIN = '''if __name__ == "__main__":
    # 直接跑这个文件就做一次备份（给命令行用）
    sys.stdout.reconfigure(encoding="utf-8")
    r = backup_now(tag="cli")
    print(json.dumps(r, ensure_ascii=False, indent=2))'''

NEW_MAIN = '''if __name__ == "__main__":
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
    print(json.dumps(r, ensure_ascii=False, indent=2))'''

if "src-restore" not in t:
    t = t.replace(OLD_MAIN, NEW_MAIN, 1)
    print("  ✅ 加命令行入口")

P.write_text(t, encoding="utf-8")

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ backup.py 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
