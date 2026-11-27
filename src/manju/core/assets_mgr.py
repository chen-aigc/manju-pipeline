# -*- coding: utf-8 -*-
"""批量操作 + 素材资产详细 + 素材更换。

三个模块：
    1. 素材清单（assets）：逐镜列出所有产物
    2. 批量操作（batch）：多镜同时做某件事
    3. 素材更换（replace）：上传本地文件替换某镜

批量操作类型：
    redo      重做（清状态，下次跑会重新生成）
    choose    统一选用某版本（如都选 v001）
    priority  把这几镜对应的任务调到高优先级
    export    导出这几镜的素材
    delete    删除这几镜的产物（需确认）

素材清单结构（每镜）：
    {
      "shot_id": "shot_017",
      "index": 17,
      "shot_type": "近景",
      "characters": ["林越"],
      "scene": "院门外",
      "files": {
        "still": {"path": ..., "size": ..., "mtime": ..., "variants": N},
        "video": {"path": ..., "size": ..., "duration": ...},
        "audio": [{"path": ..., "duration": ...}, ...]
      },
      "story_state": {...},
      "consistency": {"level": "OK", "score": ...},
      "status": "ok" / "missing" / "partial"
    }
"""
import json
import time
from pathlib import Path

from . import atomic, integrity


# ================================================================ 视频目录
#
# 为什么需要这两个模块级函数：
#   视频可能出现在两个目录 —— 管线换过输出位置：
#       早期/新管线  videos/
#       历史批次     videos_v2/（带版本号，便于新旧两批对比）
#   2026-11-28 实况：断剑月白第 1 集的 videos/ 是空的，
#   21 个片段全在 videos_v2/，而素材清单只扫 videos/
#   → 素材页显示「有视频 0/40」。
#
#   读和写都要认这两个目录：
#       读：两个都找（本函数）
#       写：写到这一镜现有视频所在的目录（replace_video 里用 find_video 判断）
#
#   抽成模块级而不是类方法，因为 AssetInventory 和 AssetReplacer
#   两个类都要用（原来是各写一份的隐患）。
VIDEO_DIRS = ("videos", "videos_v2")


def video_dirs(chapter_dir):
    """返回可能存放视频的目录列表（按读取优先级）。"""
    base = Path(chapter_dir)
    return [base / name for name in VIDEO_DIRS]


def find_video(chapter_dir, idx):
    """找第 idx 镜的视频，两个目录都找。找不到返回 None。"""
    for d in video_dirs(chapter_dir):
        if not d.is_dir():
            continue
        for pat in ("shot_%02d.mp4", "shot_%02d.mov", "fix_%02d.mp4"):
            p = d / (pat % idx)
            if p.exists():
                return p
    return None


# ================================================================ 素材清单
class AssetInventory:
    """一集的全部素材清单。"""

    def __init__(self, chapter_dir):
        self.chapter_dir = Path(chapter_dir)

    def _img_dir(self):
        return self.chapter_dir / "images"

    def _vid_dirs(self):
        """视频可能出现的目录。见模块顶部的 video_dirs()。"""
        return video_dirs(self.chapter_dir)

    def _vid_dir(self):
        """主视频目录（写入时的兜底）。读取请用 _vid_dirs。"""
        return self.chapter_dir / "videos"

    def _audio_dir(self):
        return self.chapter_dir / "audio"

    def _find_still(self, idx):
        """找第 idx 镜的静帧（多种命名）。"""
        d = self._img_dir()
        for pat in ("shot_%02d.png", "shot_%02d.jpg",
                    "fix_%02d.png", "seed_%02d.png", "fix_%02d.jpg"):
            p = d / (pat % idx)
            if p.exists():
                return p
        return None

    def _find_video(self, idx):
        """找第 idx 镜的视频。两个目录都找（见模块顶部 find_video）。"""
        return find_video(self.chapter_dir, idx)

    def _find_audio(self, idx):
        d = self._audio_dir()
        if not d.exists():
            return []
        out = []
        for p in sorted(d.glob(f"s{idx:02d}_*.mp3")):
            out.append(p)
        return out

    def _variants(self, idx):
        """第 idx 镜的变体数。"""
        vdir = self.chapter_dir / "images" / "variants" / (f"shot_{idx:03d}")
        if not vdir.exists():
            return 0
        return len([p for p in vdir.iterdir()
                    if p.suffix.lower() in (".png", ".jpg", ".mp4", ".mov")])

    def list(self, script=None, story_state=None, consistency=None):
        """生成素材清单。

        Args:
            script:       分镜脚本（有就带上镜头类型/角色）
            story_state:  剧情状态（dict）
            consistency:  一致性报告（dict）

        Returns:
            [{"shot_id": ..., "index": ..., ...}, ...]
        """
        # 确定镜头范围
        indices = set()
        shots_meta = {}

        if script and isinstance(script, dict):
            for s in (script.get("shots") or []):
                try:
                    i = int(s.get("index"))
                except (TypeError, ValueError):
                    continue
                indices.add(i)
                shots_meta[i] = s

        # 扫描目录里实际有的
        for p in self._img_dir().glob("*.png"):
            import re
            m = re.search(r"(\d+)", p.stem)
            if m:
                indices.add(int(m.group(1)))
        # 视频两个目录都要扫，否则只有 videos_v2 的项目会漏镜
        for d in self._vid_dirs():
            if not d.is_dir():
                continue
            for p in d.glob("*.mp4"):
                import re
                m = re.search(r"(\d+)", p.stem)
                if m:
                    indices.add(int(m.group(1)))

        items = []
        for idx in sorted(indices):
            meta = shots_meta.get(idx, {})
            still = self._find_still(idx)
            video = self._find_video(idx)
            audios = self._find_audio(idx)

            files = {}
            if still:
                files["still"] = {
                    "name": still.name,
                    "path": str(still),
                    "size": still.stat().st_size,
                    "mtime": time.strftime(
                        "%Y-%m-%d %H:%M:%S",
                        time.localtime(still.stat().st_mtime)),
                    "variants": self._variants(idx),
                }
            if video:
                files["video"] = {
                    "name": video.name,
                    "path": str(video),
                    "size": video.stat().st_size,
                    "mtime": time.strftime(
                        "%Y-%m-%d %H:%M:%S",
                        time.localtime(video.stat().st_mtime)),
                }
            if audios:
                files["audio"] = [
                    {"name": a.name, "path": str(a), "size": a.stat().st_size}
                    for a in audios
                ]

            has_any = bool(still or video or audios)
            complete = bool(still)
            status = ("ok" if complete else
                      ("partial" if has_any else "missing"))

            # 剧情状态
            ss = None
            if story_state and isinstance(story_state, dict):
                shots = story_state.get("shots") or {}
                for key in (f"shot_{idx:03d}", f"shot_{idx:02d}"):
                    if key in shots:
                        ss = shots[key]
                        break

            # 一致性
            cons = None
            if consistency and isinstance(consistency, dict):
                for x in (consistency.get("shots") or []):
                    if x.get("shot_id") in (f"shot_{idx:03d}",
                                            f"shot_{idx:02d}",
                                            f"shot_{idx}"):
                        cons = {"level": x.get("level"),
                                "scores": x.get("scores")}
                        break

            items.append({
                "shot_id": f"shot_{idx:03d}",
                "index": idx,
                "shot_type": meta.get("shot_type") or "",
                "characters": meta.get("characters") or [],
                "scene": meta.get("scene") or "",
                "act": meta.get("act") or "",
                "narration": (meta.get("narration") or "")[:40],
                "files": files,
                "story_state": ss,
                "consistency": cons,
                "status": status,
            })

        return items

    def summary(self, items):
        """汇总统计。"""
        total = len(items)
        with_still = sum(1 for x in items if "still" in x["files"])
        with_video = sum(1 for x in items if "video" in x["files"])
        with_audio = sum(1 for x in items if "audio" in x["files"])
        missing = sum(1 for x in items if x["status"] == "missing")
        return {
            "total": total,
            "with_still": with_still,
            "with_video": with_video,
            "with_audio": with_audio,
            "missing": missing,
            "complete_pct": round(with_still * 100.0 / total, 1) if total else 0,
        }


# ================================================================ 素材更换
class AssetReplacer:
    """上传本地文件替换某镜素材。"""

    def __init__(self, chapter_dir):
        self.chapter_dir = Path(chapter_dir)

    def replace_still(self, idx, src_file, backup=True):
        """替换静帧。"""
        d = self.chapter_dir / "images"
        d.mkdir(parents=True, exist_ok=True)
        target = d / (f"shot_{idx:02d}.png")
        shot_id = f"shot_{idx:03d}"

        # 备份旧的（如果存在）
        backup_path = None
        if backup and target.exists():
            from .versioning import ShotVersions
            sv = ShotVersions(self.chapter_dir, kind="image")
            meta = sv.add(shot_id, target,
                          reason="替换前备份", provider="local")
            backup_path = meta.get("file") if meta else None

        # 复制新文件
        atomic.atomic_copy(Path(src_file), target)
        ok, why = integrity.validate_image(target)
        if not ok:
            return False, f"图片校验失败：{why}"

        # 新文件也记一个版本（标记来源为上传）
        try:
            from .versioning import ShotVersions
            sv = ShotVersions(self.chapter_dir, kind="image")
            sv.add(shot_id, target, reason="手动上传",
                   provider="upload", seed=None)
        except Exception:  # noqa: BLE001
            pass

        return True, {
            "target": str(target),
            "backup": backup_path,
            "size": target.stat().st_size,
        }

    def replace_video(self, idx, src_file, backup=True):
        """替换视频。

        写到哪里：优先「这一镜现在视频所在的那个目录」。
            2026-11-28 之前写死 `videos/`，但断剑月白的 21 个视频在
            `videos_v2/` —— 那样替换会在 `videos/` 新建一个文件，
            磁盘上同一镜出现两份，素材清单又会读到旧的那份（读顺序 videos 在前），
            看起来就像「替换没生效」。
            所以：已有视频在哪个目录就替换哪个；没有的话才用主目录 videos/。
        """
        existing = find_video(self.chapter_dir, idx)
        if existing is not None:
            d = existing.parent
        else:
            # 这一镜还没有视频 → 用主目录（模块顶部 VIDEO_DIRS[0]）
            d = Path(self.chapter_dir) / VIDEO_DIRS[0]
        d.mkdir(parents=True, exist_ok=True)
        target = d / (f"shot_{idx:02d}.mp4")
        shot_id = f"shot_{idx:03d}"

        backup_path = None
        if backup and existing is not None and existing.exists():
            from .versioning import ShotVersions
            sv = ShotVersions(self.chapter_dir, kind="video")
            meta = sv.add(shot_id, existing,
                          reason="替换前备份", provider="local")
            backup_path = meta.get("file") if meta else None

        # 原文件不在标准名上（比如 fix_07.mp4）时，替换后要把它删掉，
        # 否则 _find_video 会先命中旧文件，替换等于没做
        stale = existing if (existing is not None
                             and existing.name != target.name) else None

        atomic.atomic_copy(Path(src_file), target)
        ok, why = integrity.validate_video(target)
        if not ok:
            return False, f"视频校验失败：{why}"

        if stale is not None:
            try:
                stale.unlink(missing_ok=True)
            except OSError:
                pass

        try:
            from .versioning import ShotVersions
            sv = ShotVersions(self.chapter_dir, kind="video")
            sv.add(shot_id, target, reason="手动上传",
                   provider="upload", seed=None)
        except Exception:  # noqa: BLE001
            pass

        return True, {
            "target": str(target),
            "backup": backup_path,
            "size": target.stat().st_size,
        }

    def restore_variant(self, idx, version, kind="image"):
        """把变体还原为正式素材。"""
        from .versioning import ShotVersions
        sv = ShotVersions(self.chapter_dir, kind=kind)
        d = self.chapter_dir / ("images" if kind == "image" else "videos")
        d.mkdir(parents=True, exist_ok=True)
        target = d / (("shot_%02d.png" if kind == "image"
                       else "shot_%02d.mp4") % idx)
        ok, msg = sv.restore(f"shot_{idx:03d}", version, target)
        return ok, msg


# ================================================================ 批量操作
class BatchOps:
    """批量操作。"""

    OPS = {
        "redo": "重做（清状态，下次跑会重新生成）",
        "choose": "统一选用某版本",
        "priority": "标记为高优先级",
        "delete": "删除这些镜头的产物（需确认）",
    }

    def __init__(self, chapter_dir, project_dir=None):
        self.chapter_dir = Path(chapter_dir)
        self.project_dir = Path(project_dir) if project_dir else self.chapter_dir.parent

    def preview(self, op, shot_indices, extra=None):
        """预览批量操作的影响。"""
        extra = extra or {}
        from .resources import size_of
        items = []
        total_size = 0

        for idx in shot_indices:
            info = {"index": idx, "shot_id": f"shot_{idx:03d}"}
            if op == "redo":
                # 要删的状态条目
                info["action"] = "清除状态，下次重新生成"
            elif op == "choose":
                ver = extra.get("version") or "v001"
                info["action"] = f"选用 {ver}"
            elif op == "priority":
                info["action"] = "标记高优先级"
            elif op == "delete":
                n = 0
                for pat, sub in (((f"shot_{idx:02d}.png"), "images"),
                                 ((f"shot_{idx:02d}.mp4"), "videos")):
                    p = self.chapter_dir / sub / pat
                    if p.exists():
                        n += size_of(p)
                info["action"] = "删除产物"
                info["size"] = n
                total_size += n
            items.append(info)

        return {
            "op": op,
            "op_desc": self.OPS.get(op, op),
            "count": len(shot_indices),
            "items": items,
            "total_size": total_size,
            "total_size_mb": round(total_size / 1024 / 1024, 1),
        }

    def execute(self, op, shot_indices, extra=None, user=""):
        """执行批量操作。"""
        extra = extra or {}
        result = {"op": op, "success": [], "failed": []}

        if op == "redo":
            result = self._batch_redo(shot_indices)
        elif op == "choose":
            result = self._batch_choose(shot_indices,
                                        version=extra.get("version") or "v001")
        elif op == "priority":
            result = {"op": op, "success": shot_indices,
                      "failed": [], "note": "标记已记录，下个任务生效"}
        elif op == "delete":
            result = self._batch_delete(shot_indices, user=user)
        else:
            result["failed"] = [{"error": f"未知操作：{op}"}]

        return result

    def _batch_redo(self, indices):
        """清除状态，让下次跑重新生成。"""
        out = {"op": "redo", "success": [], "failed": []}
        state_file = self.chapter_dir / "state.json"
        if not state_file.exists():
            out["failed"] = [{"error": "没有 state.json"}]
            return out
        try:
            data = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            out["failed"] = [{"error": f"state.json 解析失败：{exc!r}"}]
            return out

        items = data.get("items") or {}
        for idx in indices:
            cleared = False
            for prefix in ("image", "video", "audio"):
                key = f"{prefix}_{idx:02d}"
                if key in items:
                    items.pop(key)
                    cleared = True
            if cleared:
                out["success"].append(idx)
            else:
                out["failed"].append({"index": idx, "error": "没有状态记录"})

        atomic.atomic_write_text(
            state_file, json.dumps(data, ensure_ascii=False, indent=2),
            verify=integrity.validate_json)
        return out

    def _batch_choose(self, indices, version):
        """批量选用某版本。"""
        from .versioning import ShotVersions
        out = {"op": "choose", "version": version, "success": [], "failed": []}
        sv = ShotVersions(self.chapter_dir, kind="image")
        for idx in indices:
            shot_id = f"shot_{idx:03d}"
            ok, msg = sv.choose(shot_id, version)
            if ok:
                out["success"].append(idx)
            else:
                out["failed"].append({"index": idx, "error": msg})

            # 同时把变体还原为正式素材
            d = self.chapter_dir / "images"
            target = d / (f"shot_{idx:02d}.png")
            try:
                sv.restore(shot_id, version, target)
            except Exception:  # noqa: BLE001
                pass
        return out

    def _batch_delete(self, indices, user=""):
        """删除这些镜头的产物（先进回收站）。"""
        from .trash import trash
        from .. import config

        out = {"op": "delete", "success": [], "failed": [],
               "trash_id": None}
        use_trash = getattr(config, "TRASH_ENABLED", True)

        to_remove = []
        for idx in indices:
            for name, sub in (((f"shot_{idx:02d}.png"), "images"),
                              ((f"shot_{idx:02d}.mp4"), "videos"),
                              ((f"shot_{idx:02d}.jpg"), "images")):
                p = self.chapter_dir / sub / name
                if p.exists():
                    to_remove.append(p)
            for p in (self.chapter_dir / "audio").glob(f"s{idx:02d}_*.mp3"):
                to_remove.append(p)

        if not to_remove:
            return out

        freed = sum(_p.stat().st_size for _p in to_remove
                    if _p.exists())

        if use_trash:
            tid = trash.move(to_remove, op="batch.delete", user=user,
                             note=f"批量删除 {len(indices)} 个镜头")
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
        return out
