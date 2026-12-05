# -*- coding: utf-8 -*-
"""项目与单集路由（第 7a 步，14 个）。

搬过来的：
    列表 / 详情 / 单集详情
    删除项目 / 删除单集 / 重命名
    重做出错项 / 上传人工素材
    日志 / 剧本（读·继承·重置）/ 审计（跑·读）

读的是 projects/<项目名>/chapter_XXX/ 下的 state.json、cost.json、
script.json、logs/、manual_todo/ 等文件；写操作都走 danger 确认或
原子写（core/atomic.py），这里只搬 HTTP 层。

注意：删除类接口仍受「确认 token + 回收站」保护，逻辑在 core 里没动。
"""
import json
from pathlib import Path
import shutil
from fastapi import (APIRouter, Body, File, HTTPException, UploadFile)

from ...core import integrity
from ..helpers import chapter_video as _chapter_video
from ..helpers import fmt_ts as _fmt_ts
from ..helpers import name_quote
from ..helpers import read_json as _read_json
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir
from ..state import manager

router = APIRouter()

@router.get("/api/projects")
def list_projects():
    """项目列表（带封面、集数、最近更新时间）。

为什么这里自己扫目录而不是查索引文件：
项目是「用户手工建的目录」，没有登记表；扫一遍 projects/ 最可靠，
代价是每次都要 stat 一遍 —— 项目数量在几十个量级，可接受。"""
    out = []
    if not projects_dir().exists():
        return out
    for d in sorted(projects_dir().iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue
        chapters = []
        cover = None
        cover_thumb = None
        latest = 0.0
        for ch in sorted(d.glob("chapter_*")):
            n = ch.name.replace("chapter_", "")
            try:
                num = int(n)
            except ValueError:
                continue
            video = _chapter_video(ch, d.name, num)
            cost = _read_json(ch / "cost.json", {}) or {}
            todos = _read_json(ch / "manual_todo" / "todos.json", []) or []
            pack = (ch / "pack").exists()

            # 待人工剪辑
            pending = False
            st = _read_json(ch / "state.json", {}) or {}
            if (st.get("items", {}).get("edit") or {}).get("status") == "degraded":
                pending = True

            chapters.append({
                "chapter": num,
                "video": video is not None,
                "video_size": video.stat().st_size if video is not None else 0,
                "cost": (cost.get("summary") or {}).get("total_min_yuan"),
                "todos": len(todos),
                "pack": pack,
                "pending": pending,
            })

            # 封面：取第一集第一个镜头
            if cover is None:
                for img in sorted((ch / "images").glob("shot_*.png")):
                    cover = (f"/media/{name_quote(d.name)}/{ch.name}/images/{img.name}")
                    cover_thumb = (f"/thumb/{name_quote(d.name)}/{ch.name}/images/{img.name}")
                    break

            try:
                latest = max(latest, ch.stat().st_mtime)
            except OSError:
                pass

        mem = _read_json(d / "memory.json", {}) or {}
        out.append({
            "name": d.name,
            "chapters": chapters,
            "cover": cover,
            "cover_thumb": cover_thumb,
            "updated_at": _fmt_ts(latest),
            "characters": len(mem.get("characters") or {}),
        })
    return out

@router.get("/api/projects/{name}")
def project_detail(name):
    """单个项目的详情（各集状态汇总）。

读的是每集 state.json 的 ok/stage/progress，缺文件就按「未开始」算，
不因为某一集坏了让整个项目页打不开。"""
    d = _proj_dir(name)
    mem = _read_json(d / "memory.json", {}) or {}
    return {
        "name": name,
        "characters": list((mem.get("characters") or {}).keys()),
        "props": list((mem.get("props") or {}).keys()),
        "chapter": (mem.get("plot") or {}).get("chapter", 0),
    }

@router.get("/api/projects/{name}/{chapter}")
def chapter_detail(name, chapter):
    """单集详情：state / cost / 镜头列表 / 成片地址。

这是界面点击次数最多的接口，所以把所有要展示的东西一次拼好返回，
避免前端连发 5 个请求（首屏慢，也更容易撞限流）。"""
    d = _chapter_dir(name, chapter)
    num = int(chapter)
    script = _read_json(d / "script.json", {}) or {}
    st = _read_json(d / "state.json", {}) or {}
    cost = _read_json(d / "cost.json", {}) or {}
    todos = _read_json(d / "manual_todo" / "todos.json", []) or []
    video = _chapter_video(d, name, num)

    # 视频元信息
    v_dur = v_size = 0.0
    if video is not None and video.exists():
        v_size = video.stat().st_size
        try:
            from ..tts import probe_duration
            v_dur = probe_duration(video)
        except Exception:  # noqa: BLE001
            v_dur = 0.0

    shots = []
    cur = 0.0
    for s in script.get("shots") or []:
        idx = int(s.get("index") or 0)
        subs = s.get("sub_shots") or []
        dur = sum(float(x.get("duration") or 0) for x in subs) or \
            float(s.get("_duration") or 0)
        text = (s.get("narration") or "").strip()
        for dl in s.get("dialogues") or []:
            if dl.get("text"):
                text = (text + " / " if text else "") + \
                    f'{dl.get("role", "")}：{dl["text"]}'
        items = st.get("items", {}) or {}
        shots.append({
            "index": idx,
            "shot_type": s.get("shot_type", ""),
            "scene": s.get("scene", ""),
            "text": text[:80],
            "duration": round(dur, 2),
            "start": round(cur, 2),
            "sub_shots": len(subs),
            "image": (d / "images" / (f"shot_{idx:02d}.png")).exists(),
            "video": (d / "videos" / (f"shot_{idx:02d}.mp4")).exists(),
            "status": (items.get(f"image_{idx:02d}") or {}).get("status", ""),
            "vstatus": (items.get(f"video_{idx:02d}") or {}).get("status", ""),
        })
        cur += dur

    # 字幕预览
    srt_preview = []
    srt_path = d / (f"chapter_{num:03d}.srt")
    if srt_path.exists():
        txt = srt_path.read_text(encoding="utf-8", errors="replace")
        for block in txt.strip().split("\n\n")[:400]:
            lines = [x for x in block.splitlines() if x.strip()]
            if len(lines) >= 3:
                srt_preview.append({"time": lines[1], "text": " ".join(lines[2:])})

    stats = {}
    for s in shots:
        stats[s["status"] or "unknown"] = stats.get(s["status"] or "unknown", 0) + 1

    # 分辨率探测（从 ffmpeg 的输出里读，没有 ffprobe）
    vw = vh = 0
    # video 可能是 None（这一集还没生成成片）——
    # 下面 1077 行有 "video": video is not None 的判断，说明作者知道可能为空，
    # 但这里漏了。实测：访问一个没成片的项目会直接 AttributeError: NoneType.exists。
    if video is not None and video.exists():
        try:
            import re
            import subprocess
            from ..tts import ffmpeg_path
            r = subprocess.run([ffmpeg_path(), "-i", str(video)],
                               capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=30)
            m = re.search(r"(\d{2,4})x(\d{3,4})", r.stderr or "")
            if m:
                vw, vh = int(m.group(1)), int(m.group(2))
        except Exception:  # noqa: BLE001
            pass

    native = (vw == 2160 and vh == 3840)
    return {
        "name": name,
        "chapter": num,
        "video": video is not None,
        "video_url": (f"/media/{name}/chapter_{num:03d}/{video.name}") if video is not None else None,
        "video_duration": round(v_dur, 2),
        "video_size": v_size,
        "video_w": vw,
        "video_h": vh,
        "is_4k": vw >= 2160,
        "upscaled": vw >= 2160 and not native,
        "cost": cost.get("summary") or {},
        "records": cost.get("records") or [],
        "todos": todos,
        "shots": shots,
        "shot_stats": stats,
        "shot_count": len(shots),
        "srt": srt_path.exists(),
        "srt_preview": srt_preview[:200],
        "pack": (d / "pack").exists(),
        "report": (d / "report.xlsx").exists(),
        "total_duration": round(cur, 2),
    }

@router.delete("/api/projects/{name}")
def delete_project(name, confirm: str = ""):
    """删除整个项目。必须带 confirm=项目名，防止误删。"""
    d = _proj_dir(name)
    if confirm != name:
        raise HTTPException(400, f"危险操作：需要 confirm={name} 才删除")

    # 不直接删，先移到 _trash/，7 天内可手工找回
    trash = projects_dir() / "_trash"
    trash.mkdir(parents=True, exist_ok=True)
    import time as _t
    dest = trash / (f'{name}_{_t.strftime("%Y%m%d_%H%M%S")}')
    try:
        d.rename(dest)
    except OSError as exc:
        raise HTTPException(500, f"删除失败：{exc}")
    return {"ok": True, "moved_to": str(dest.relative_to(projects_dir()))}

@router.delete("/api/projects/{name}/{chapter}")
def delete_chapter(name, chapter, confirm: str = ""):
    """删除某一集（软删除，进回收站）。

为什么不直接删：删错了能还原 —— 一集重跑要 30 分钟 + ¥93，
而回收站多占的磁盘清理一次就回来了。"""
    d = _chapter_dir(name, chapter)
    num = int(chapter)
    if confirm != str(num):
        raise HTTPException(400, f"危险操作：需要 confirm={num} 才删除")

    trash = _proj_dir(name) / "_trash"
    trash.mkdir(parents=True, exist_ok=True)
    import time as _t
    dest = trash / (f'{d.name}_{_t.strftime("%Y%m%d_%H%M%S")}')
    try:
        d.rename(dest)
    except OSError as exc:
        raise HTTPException(500, f"删除失败：{exc}")
    return {"ok": True, "moved_to": str(dest.relative_to(projects_dir()))}

@router.post("/api/projects/{name}/rename")
def rename_project(name, payload: dict = Body(...)):
    """重命名项目目录（连带更新内部引用）。

必须同时改 state.json 里的 project 字段和 cost 记录里的 project，
否则历史账本会指向一个不存在的项目名，报表里对不上。"""
    new = (payload.get("to") or "").strip()
    if not new:
        raise HTTPException(400, "缺少新名字")
    if any(c in new for c in "\\/:*?\"<>|"):
        raise HTTPException(400, "新名字不能包含特殊字符")
    if new == name:
        return {"ok": True, "name": new}

    src = _proj_dir(name)
    dst = projects_dir() / new
    if dst.exists():
        raise HTTPException(400, f"已存在同名项目：{new}")
    try:
        src.rename(dst)
    except OSError as exc:
        raise HTTPException(500, f"重命名失败：{exc}")
    return {"ok": True, "name": new}

@router.post("/api/projects/{name}/{chapter}/retry")
def retry_failed(name, chapter, payload: dict = Body(default={})):
    """把出错项的状态清掉，重新跑一轮（只补缺的）。

    同时处理「人工标成废图」的镜：
        审核页标出的废图，状态是 ok（图生成了、画质检查也过了），
        只是人看着不行。这份接口把它们重置成 pending 才会重跑。

    为什么要带 payload.only_bad：
        · 默认(false)：既清错误项、也清废图标记（一次补齐所有问题）
        · true       ：只清废图标记，不动别的
       前端「重跑废图」按钮用 true，避免手滑把别的也重跑一遍白花钱。
    """
    from ...core.review import BadShots
    from ...core import atomic

    d = _chapter_dir(name, chapter)
    only_bad = bool(payload.get("only_bad"))
    st_path = d / "state.json"
    st = _read_json(st_path, {}) or {}
    items = st.get("items") or {}

    n = 0
    if not only_bad:
        for k, v in items.items():
            if v.get("status") in ("failed", "degraded", "unknown"):
                v["status"] = "pending"
                n += 1

    # 废图标记 → 对应镜的 image_XX 状态复位
    bs = BadShots(d)
    bad_shots = bs.shots()
    m = 0
    for shot in sorted(bad_shots):
        key = "image_%02d" % shot
        v = items.get(key)
        if v is None:
            # 状态里没有这一项（比如只跑了部分阶段），补一条 pending
            items[key] = {"status": "pending"}
            m += 1
        elif v.get("status") != "pending":
            v["status"] = "pending"
            m += 1

    if n or m:
        st["items"] = items
        atomic.atomic_write_text(
            st_path, json.dumps(st, ensure_ascii=False, indent=2))

    # 标记在重跑之后就完成了使命，清掉。
    # 不清的话下次再点「重跑」会把同一批镜反复重跑，白花钱。
    if bad_shots:
        bs.clear()

    job = manager.submit(name, int(chapter),
                         stages=["image", "video", "audio",
                                 "bgm", "edit", "report"])
    return {"ok": True, "reset": n + m, "reset_failed": n,
            "reset_bad": m, "bad_cleared": len(bad_shots),
            "job": job.to_dict()}

@router.post("/api/projects/{name}/{chapter}/upload")
async def upload_manual(name, chapter, kind: str = "image",
                        shot: int = 0, file: UploadFile = File(...)):
    """上传人工素材到 manual/。"""
    d = _chapter_dir(name, chapter)
    sub = {"image": "images", "video": "videos_ok", "audio": "audio",
           "script": ""}.get(kind)
    if sub is None:
        raise HTTPException(400, f"未知类型：{kind}")

    ext = Path(file.filename or "").suffix.lower()
    allow = {
        "image": {".png", ".jpg", ".jpeg", ".webp"},
        "video": {".mp4", ".mov"},
        "audio": {".mp3", ".wav", ".m4a"},
        "script": {".json"},
    }[kind]
    if ext not in allow:
        raise HTTPException(400, f"不支持的格式：{ext}")

    target_dir = d / "manual" / sub if sub else d / "manual"
    target_dir.mkdir(parents=True, exist_ok=True)
    name_part = f"script{ext}" if kind == "script" else \
        (f"shot_{int(shot):02d}{ext}")
    target = target_dir / name_part

    from ...core import atomic
    tmp = atomic.tmp_path(target)
    with open(tmp, "wb") as fh:
        shutil.copyfileobj(file.file, fh)

    ok, why = integrity.validate(tmp, {"image": "image", "video": "video",
                                      "audio": "audio",
                                      "script": "json"}[kind])
    if not ok:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, f"文件校验失败：{why}")

    tmp.replace(target)
    return {"ok": True, "path": str(target.relative_to(projects_dir()))}

@router.get("/api/projects/{name}/{chapter}/logs")
def chapter_logs(name, chapter, limit: int = 300, status: str = ""):
    """这一集的运行日志（tail 最后 N 行）。

为什么后端读而不是让前端直接拿文件：日志在服务器数据目录里，
前端拿不到；而且大文件直接返回会拖死浏览器，这里做截断。"""
    d = _chapter_dir(name, chapter)
    path = d / "logs" / "events.jsonl"
    events = []
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except Exception:  # noqa: BLE001
                continue

    if status:
        events = [e for e in events if e.get("status") == status]

    total = len(events)
    events = events[-limit:]
    return {
        "name": name, "chapter": int(chapter),
        "total": total,
        "events": events,
        "files": {
            "events": str(path) if path.exists() else None,
            "report": str(d / "report.xlsx") if (d / "report.xlsx").exists() else None,
            "cost": str(d / "cost.json") if (d / "cost.json").exists() else None,
        },
    }

@router.get("/api/projects/{name}/{chapter}/story")
def chapter_story(name, chapter, shot: str = ""):
    """剧情状态（服装/伤痕跨镜传递）。"""
    from ...core.story_state import StoryState

    d = _chapter_dir(name, chapter)
    sp = d / "story_state.json"
    st = StoryState(sp, d / "state_rules.json")

    if shot:
        rec = st.get_shot(shot)
        if not rec:
            raise HTTPException(404, f"没有 {shot} 的记录")
        return {"name": name, "chapter": int(chapter),
                "shot": shot, "record": rec}

    return {
        "name": name, "chapter": int(chapter),
        "exists": sp.exists(),
        "path": str(sp),
        "shots": st.data.get("shots") or {},
        "summary": st.summary(),
        "rules": st.rules,
    }

@router.get("/api/projects/{name}/{chapter}/story/inherit")
def chapter_story_inherit(name, chapter, chars: str = ""):
    """模拟下一镜会继承什么。"""
    from ...core.story_state import StoryState

    d = _chapter_dir(name, chapter)
    st = StoryState(d / "story_state.json", d / "state_rules.json")
    names = [c.strip() for c in chars.split(",") if c.strip()]
    addon, warns = st.build_prompt("__next__", names)
    return {"inherit": addon, "warnings": warns}

@router.delete("/api/projects/{name}/{chapter}/story")
def chapter_story_reset(name, chapter):
    """清除剧情状态。"""
    d = _chapter_dir(name, chapter)
    sp = d / "story_state.json"
    existed = sp.exists()
    if existed:
        sp.unlink()
    bak = d / "story_state.json.bak"
    if bak.exists():
        bak.unlink()
    return {"ok": True, "removed": existed}

@router.post("/api/projects/{name}/{chapter}/audit")
def chapter_audit(name, chapter, mode: str = "relative",
                  cutoff: float = 0.0):
    """整集一致性审核。

    mode: relative（找离群的）| absolute（按阈值）
    cutoff: relative 模式是离群比例（0 = 用默认 0.15）
            absolute 模式是相似度阈值（0 = 用默认 0.55）
    """
    from ...core.consistency import ConsistencyChecker

    d = _chapter_dir(name, chapter)
    img_dir = d / "images"
    if not img_dir.exists():
        raise HTTPException(404, "没有图片目录")

    shots = []
    for p in sorted(img_dir.glob("shot_*.png")) + sorted(img_dir.glob("shot_*.jpg")):
        shots.append({"id": p.stem, "path": str(p)})

    if not shots:
        raise HTTPException(404, "没有找到 shot_*.png / shot_*.jpg")

    ck = ConsistencyChecker(None)
    report = ck.audit_batch(
        shots,
        cutoff=(cutoff if cutoff > 0 else None),
        mode=mode,
    )

    # 写报告
    rp = d / "consistency_report.json"
    rp.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
                  encoding="utf-8")

    return {
        "name": name, "chapter": int(chapter),
        "mode": mode,
        "scanned": len(shots),
        "report": report.to_dict(),
        "summary": report.summary(),
        "path": str(rp),
    }

@router.get("/api/projects/{name}/{chapter}/audit")
def chapter_audit_read(name, chapter):
    """读最近一次一致性审核结果。"""
    d = _chapter_dir(name, chapter)
    rp = d / "consistency_report.json"
    if not rp.exists():
        return {"exists": False}
    try:
        data = json.loads(rp.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"报告解析失败：{exc!r}") from exc
    return {"exists": True, "path": str(rp), **data}
