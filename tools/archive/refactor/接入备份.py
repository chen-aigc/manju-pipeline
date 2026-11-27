# -*- coding: utf-8 -*-
"""把备份接进服务：启动时自动备份一次 + 手动触发接口。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")
t = P.read_text(encoding="utf-8")
n = 0


def rep(old, new, label):
    global t, n
    if old not in t:
        print("  ❌ %s" % label)
        return False
    t = t.replace(old, new, 1)
    n += 1
    print("  ✅ %s" % label)
    return True


# ---------- 1. 启动时后台备份 ----------
rep('''app = FastAPI(title="漫剧工厂", docs_url="/api/docs")
manager = JobManager(PROJECTS)''',
    '''app = FastAPI(title="漫剧工厂", docs_url="/api/docs")
manager = JobManager(PROJECTS)


def _startup_backup():
    """启动时在后台补一次备份（今天没备过才做）。

    放线程里是因为备份要读写 200KB 文件，同步做会拖慢启动；
    而且备份失败了也不该影响服务起来。
    """
    try:
        from ..core import backup as _bk
        _bk.auto_backup()
    except Exception as exc:  # noqa: BLE001
        print(f"[备份] 启动备份失败（不影响服务）：{exc!r}")


threading.Thread(target=_startup_backup, name="startup-backup",
                 daemon=True).start()''',
    "启动时后台备份")

# ---------- 2. 备份接口（插在“媒体”区块之前） ----------
rep('''# ---------------------------------------------------------------- 媒体
THUMB_CACHE = PROJECTS.parent / ".cache" / "thumbs"''',
    '''# ---------------------------------------------------------------- 备份
@app.post("/api/backup")
def create_backup():
    """手动做一次备份（账本 + 关键 JSON）。"""
    from ..core import backup

    r = backup.backup_now(tag="manual")
    if not r.get("ok"):
        raise HTTPException(500, "备份失败")
    return r


@app.get("/api/backup")
def list_backups():
    """列出已有备份。"""
    from ..core import backup

    items = backup.list_backups()
    return {
        "count": len(items),
        "items": items,
        "root": str(backup.BACKUP_ROOT),
        "keep": backup.KEEP,
    }


# ---------------------------------------------------------------- 媒体
THUMB_CACHE = PROJECTS.parent / ".cache" / "thumbs"''',
    "备份接口")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)

import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ server 编译通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 编译失败:", exc)
