# -*- coding: utf-8 -*-
"""把删除操作改成先进回收站，并加回收站 API。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

# ============ 1. resources.py：_remove 改成走回收站 ============
P1 = r'D:\deepseek文件区\manju\src\manju\core\resources.py'
t = io.open(P1, encoding='utf-8').read()
o1 = t
changes = []

OLD = '''def _remove(path):
    """删文件或目录，返回 (ok, msg)。"""
    p = Path(path)
    try:
        if p.is_file():
            p.unlink()
        elif p.is_dir():
            shutil.rmtree(p)
        else:
            return False, "路径不存在"
        return True, "已删除"
    except Exception as exc:  # noqa: BLE001
        return False, repr(exc)'''

NEW = '''def _remove(path, use_trash=True, op="resource.cleanup", user=""):
    """删文件或目录，返回 (ok, msg)。

    默认走回收站（可撤销）。回收站不可用时才真删。
    """
    p = Path(path)
    if not p.exists():
        return False, "路径不存在"

    # 优先走回收站
    if use_trash:
        try:
            from .trash import trash
            from .. import config
            if getattr(config, "TRASH_ENABLED", True):
                tid = trash.move([p], op=op, user=user)
                if tid:
                    return True, "已移入回收站（%s）" % tid
        except Exception:  # noqa: BLE001
            pass

    # 兜底：真删
    try:
        if p.is_file():
            p.unlink()
        elif p.is_dir():
            shutil.rmtree(p)
        return True, "已删除"
    except Exception as exc:  # noqa: BLE001
        return False, repr(exc)'''

if OLD in t:
    t = t.replace(OLD, NEW, 1)
    changes.append("resources._remove 走回收站")

# cleanup 加 user 参数
OLD2 = '''    def cleanup(self, dry_run=True, max_safety="aggressive", kinds=None):'''
NEW2 = '''    def cleanup(self, dry_run=True, max_safety="aggressive", kinds=None,
                user="", use_trash=True):'''
if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    changes.append("cleanup 加 user 参数")

OLD3 = '''            ok, msg = _remove(e.path)
            if ok:'''
NEW3 = '''            ok, msg = _remove(e.path, use_trash=use_trash,
                              op="resource.cleanup", user=user)
            if ok:'''
if OLD3 in t:
    t = t.replace(OLD3, NEW3, 1)
    changes.append("cleanup 传 user")

# lru 也加
OLD4 = '''    def lru_evict(self, target_free_mb=1000, dry_run=True):'''
NEW4 = '''    def lru_evict(self, target_free_mb=1000, dry_run=True,
                  user="", use_trash=True):'''
if OLD4 in t:
    t = t.replace(OLD4, NEW4, 1)
    changes.append("lru 加 user 参数")

OLD5 = '''            else:
                ok, _ = _remove(e.path)
                if ok:'''
NEW5 = '''            else:
                ok, _ = _remove(e.path, use_trash=use_trash,
                               op="resource.lru", user=user)
                if ok:'''
if OLD5 in t:
    t = t.replace(OLD5, NEW5, 1)
    changes.append("lru 走回收站")

io.open(P1, 'w', encoding='utf-8').write(t)
print("resources.py 修改:")
for c in changes:
    print("  -", c)
print()

# ============ 2. assets_mgr.py：批量删除走回收站 ============
P2 = r'D:\deepseek文件区\manju\src\manju\core\assets_mgr.py'
t2 = io.open(P2, encoding='utf-8').read()
o2 = t2
changes2 = []

OLD_B = '''    def _batch_delete(self, indices):
        """删除这些镜头的产物。"""
        out = {"op": "delete", "success": [], "failed": []}
        freed = 0
        for idx in indices:
            removed = []
            for name, sub in ((("shot_%02d.png" % idx), "images"),
                              (("shot_%02d.mp4" % idx), "videos"),
                              (("shot_%02d.jpg" % idx), "images")):
                p = self.chapter_dir / sub / name
                if p.exists():
                    try:
                        sz = p.stat().st_size
                        p.unlink()
                        removed.append(name)
                        freed += sz
                    except Exception as exc:  # noqa: BLE001
                        out["failed"].append({"index": idx, "error": repr(exc)})
            # 音频
            for p in (self.chapter_dir / "audio").glob("s%02d_*.mp3" % idx):
                try:
                    freed += p.stat().st_size
                    p.unlink()
                    removed.append(p.name)
                except Exception:  # noqa: BLE001
                    pass
            if removed:
                out["success"].append(idx)

        out["freed_mb"] = round(freed / 1024 / 1024, 1)
        return out'''

NEW_B = '''    def _batch_delete(self, indices, user=""):
        """删除这些镜头的产物（先进回收站）。"""
        from .trash import trash
        from .. import config

        out = {"op": "delete", "success": [], "failed": [],
               "trash_id": None}
        use_trash = getattr(config, "TRASH_ENABLED", True)

        to_remove = []
        for idx in indices:
            for name, sub in ((("shot_%02d.png" % idx), "images"),
                              (("shot_%02d.mp4" % idx), "videos"),
                              (("shot_%02d.jpg" % idx), "images")):
                p = self.chapter_dir / sub / name
                if p.exists():
                    to_remove.append(p)
            for p in (self.chapter_dir / "audio").glob("s%02d_*.mp3" % idx):
                to_remove.append(p)

        if not to_remove:
            return out

        freed = sum(_p.stat().st_size for _p in to_remove
                    if _p.exists())

        if use_trash:
            tid = trash.move(to_remove, op="batch.delete", user=user,
                             note="批量删除 %d 个镜头" % len(indices))
            out["trash_id"] = tid
            if tid:
                out["success"] = list(indices)
            else:
                out["failed"] = [{"error": "移入回收站失败"}]
        else:
            for p in to_remove:
                try:
                    p.unlink()
                except Exception as exc:  # noqa: BLE001
                    out["failed"].append({"path": str(p), "error": repr(exc)})
            out["success"] = list(indices)

        out["freed_mb"] = round(freed / 1024 / 1024, 1)
        return out'''

if OLD_B in t2:
    t2 = t2.replace(OLD_B, NEW_B, 1)
    changes2.append("批量删除走回收站")

# execute 传 user
OLD_E = '''    def execute(self, op, shot_indices, extra=None):
        """执行批量操作。"""
        extra = extra or {}
        result = {"op": op, "success": [], "failed": []}'''
NEW_E = '''    def execute(self, op, shot_indices, extra=None, user=""):
        """执行批量操作。"""
        extra = extra or {}
        result = {"op": op, "success": [], "failed": []}'''
if OLD_E in t2:
    t2 = t2.replace(OLD_E, NEW_E, 1)
    changes2.append("execute 加 user")

OLD_E2 = '''        elif op == "delete":
            result = self._batch_delete(shot_indices)'''
NEW_E2 = '''        elif op == "delete":
            result = self._batch_delete(shot_indices, user=user)'''
if OLD_E2 in t2:
    t2 = t2.replace(OLD_E2, NEW_E2, 1)
    changes2.append("execute 传 user 到删除")

io.open(P2, 'w', encoding='utf-8').write(t2)
print("assets_mgr.py 修改:")
for c in changes2:
    print("  -", c)
