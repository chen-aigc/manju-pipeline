# -*- coding: utf-8 -*-
"""从一集里抽出「素材一致」的那一段，单独整理成一个干净样本。

为什么需要这个：

    实际跑的过程中，同一集目录里会混进来自不同批次的产物——
    换了画风重跑一半、降了分辨率补图、试参数留下的中间版本。
    它们文件名一样（shot_07.png），只是放在不同目录（images / images_v2），
    于是「目录里有什么」和「这一集实际是什么样」对不上了。

    断剑月白这一集就是这样：
        images_v2  21 镜（水墨 1080×1920，14:07 跑）
        images     40 镜（厚涂 720×1280，17:00 跑）
        videos_v2  21 条（14:18 生成，对应水墨那批）
        → 真正一致的只有镜 1-21，后面 19 镜只有厚涂图，没有视频

    与其在一堆混杂目录里反复猜，不如把确定一致的部分抽出来，
    给它一个干净的目录结构，剩下的问题单列。

输出结构：
    <out>/
        说明.md              这份样本的边界和来源
        分镜图/              shot_NN.png（只含一致的镜）
        视频/                shot_NN.mp4（有视频的镜）
        配音/                原始配音文件
        剧本.json            裁到这一段
        manifest.json        机器可读的清单
"""
import json
import shutil
from pathlib import Path


def _find_shot(dirs, idx, exts=(".png", ".jpg")):
    """按目录优先级找某一镜的图。"""
    for d in dirs:
        if not d.exists():
            continue
        for ext in exts:
            for pat in (f"shot_{idx:02d}{ext}",
                        f"shot_{idx:03d}{ext}"):
                p = d / pat
                if p.exists():
                    return p
    return None


def _find_video(dirs, idx):
    for d in dirs:
        if not d.exists():
            continue
        for pat in (f"shot_{idx:02d}.mp4", f"shot_{idx:03d}.mp4"):
            p = d / pat
            if p.exists():
                return p
    return None


def extract_consistent(chapter_dir, out_dir, max_shot=None,
                       image_dirs=None, video_dirs=None, note=""):
    """抽出素材一致的镜段。

    Args:
        chapter_dir: 源集目录
        out_dir:     输出目录
        max_shot:    只保留镜号 <= 这个值的镜（None = 不过滤）
        image_dirs:  按优先级搜索的图目录名列表
        video_dirs:  按优先级搜索的视频目录名
        note:        写进说明的额外备注

    Returns:
        dict: {ok, shots, with_image, with_video, out_dir, warnings}
    """
    chapter_dir = Path(chapter_dir)
    out_dir = Path(out_dir)
    image_dirs = image_dirs or ["images_v2", "images"]
    video_dirs = video_dirs or ["videos_v2", "videos"]

    script_p = chapter_dir / "script.json"
    script = {}
    if script_p.exists():
        try:
            script = json.loads(script_p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            script = {}

    shots = script.get("shots") or []
    warnings = []

    img_search = [chapter_dir / d for d in image_dirs]
    vid_search = [chapter_dir / d for d in video_dirs]

    kept = []
    for s in shots:
        idx = int(s.get("index") or 0)
        if not idx:
            continue
        if max_shot is not None and idx > int(max_shot):
            continue

        img = _find_shot(img_search, idx)
        if img is None:
            warnings.append(f"镜 {idx:02d} 缺图片")
            continue
        vid = _find_video(vid_search, idx)

        kept.append({
            "index": idx,
            "shot": s,
            "image": img,
            "video": vid,
        })

    if not kept:
        return {"ok": False, "reason": "没有可用镜头",
                "out_dir": str(out_dir), "warnings": warnings}

    # ---- 建目录 ----
    dirs = {
        "img": out_dir / "分镜图",
        "vid": out_dir / "视频",
        "audio": out_dir / "配音",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)

    # ---- 复制 ----
    n_img = 0
    n_vid = 0
    for item in kept:
        try:
            shutil.copy2(item["image"], dirs["img"] / item["image"].name)
            n_img += 1
        except Exception as exc:  # noqa: BLE001
            warnings.append(f'复制 {item["image"].name} 失败：{exc}')
        if item["video"]:
            try:
                shutil.copy2(item["video"],
                             dirs["vid"] / item["video"].name)
                n_vid += 1
            except Exception as exc:  # noqa: BLE001
                warnings.append(f'复制 {item["video"].name} 失败：{exc}')

    # ---- 配音：从素材包或 audio 目录搬过来 ----
    n_audio = 0
    for cand in (chapter_dir / "素材包_断剑月白_第01集" / "03_配音",
                 chapter_dir / "audio"):
        if cand.exists():
            for f in cand.iterdir():
                if f.is_file() and f.suffix.lower() in (".mp3", ".wav"):
                    try:
                        shutil.copy2(f, dirs["audio"] / f.name)
                        n_audio += 1
                    except Exception:  # noqa: BLE001
                        pass

    # ---- 裁剪剧本 ----
    new_script = dict(script)
    new_script["shots"] = [item["shot"] for item in kept]
    (out_dir / "剧本.json").write_text(
        json.dumps(new_script, ensure_ascii=False, indent=2),
        encoding="utf-8")

    # ---- manifest ----
    manifest = {
        "source": str(chapter_dir),
        "max_shot": max_shot,
        "shot_count": len(kept),
        "with_image": n_img,
        "with_video": n_vid,
        "audio": n_audio,
        "shots": [
            {
                "index": item["index"],
                "image": item["image"].name,
                "video": item["video"].name if item["video"] else "",
                "scene": item["shot"].get("scene", ""),
                "shot_type": item["shot"].get("shot_type", ""),
            }
            for item in kept
        ],
        "warnings": warnings,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- 说明 ----
    first = kept[0]["index"]
    last = kept[-1]["index"]
    lines = [
        f"# 干净样本 · 第 {first}~{last} 镜",
        "",
        f"从 `{chapter_dir}` 抽出。",
        "",
        "## 为什么只取这一段",
        "",
        "同一集目录里混了不同批次的产物：换了画风重跑一半、"
        "换了分辨率补图，文件名都一样，分不清哪张是哪版。",
        "这里只保留「图、视频、剧本三者都对应得上」的那一段。",
        "",
        "## 内容",
        "",
        "| 项 | 数量 |",
        "|---|---|",
        f"| 镜头 | {len(kept)} |",
        f"| 分镜图 | {n_img} |",
        f"| 视频 | {n_vid} |",
        f"| 配音 | {n_audio} |",
        "",
    ]
    if note:
        lines += ["## 备注", "", note, ""]

    if warnings:
        lines += ["## 警告", ""]
        for w in warnings:
            lines.append("- " + w)
        lines.append("")

    lines += [
        "## 目录",
        "",
        "```",
        "分镜图/     shot_NN.png",
        "视频/       shot_NN.mp4",
        "配音/       旁白_镜NN_xxx.mp3",
        "剧本.json   裁到这一段的剧本",
        "manifest.json  机器可读清单",
        "```",
    ]
    (out_dir / "说明.md").write_text("\n".join(lines), encoding="utf-8")

    return {
        "ok": True,
        "out_dir": str(out_dir),
        "shots": len(kept),
        "with_image": n_img,
        "with_video": n_vid,
        "audio": n_audio,
        "warnings": warnings,
    }
