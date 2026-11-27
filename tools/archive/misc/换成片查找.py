# -*- coding: utf-8 -*-
"""把 server.py 里剩下几处写死的 chapter_%03d.mp4 换成 _chapter_video()。

四处：
    798  项目列表里每集的成片标记
    883  统计里的「已成片集数」
    2699 任务详情里的 has_video / video_size
    2794 集列表里的 video / size_mb
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

p = Path(r"D:\deepseek文件区\manju\src\manju\web\server.py")
t = p.read_text(encoding="utf-8")
orig = t

# 798
t = t.replace(
    '            video = ch / ("chapter_%03d.mp4" % num)\n'
    '            cost = _read_json(ch / "cost.json", {}) or {}',
    '            video = _chapter_video(ch, name, num)\n'
    '            cost = _read_json(ch / "cost.json", {}) or {}',
    1)

# 883
t = t.replace(
    '                if (ch / ("chapter_%03d.mp4" % num)).exists():\n'
    '                    videos_total += 1',
    '                if _chapter_video(ch, name, num) is not None:\n'
    '                    videos_total += 1',
    1)

# 2699
t = t.replace(
    '            video = ch / ("chapter_%03d.mp4" % j.chapter)',
    '            video = _chapter_video(ch, j.project, j.chapter)',
    1)
t = t.replace(
    '            data["has_video"] = video.exists()\n'
    '            data["video_size"] = video.stat().st_size if video.exists() else 0',
    '            data["has_video"] = video is not None\n'
    '            data["video_size"] = video.stat().st_size if video is not None else 0',
    1)

# 2794
t = t.replace(
    '        video = ch / ("chapter_%03d.mp4" % num)\n'
    '        cost = _read_json(ch / "cost.json", {}) or {}',
    '        video = _chapter_video(ch, name, num)\n'
    '        cost = _read_json(ch / "cost.json", {}) or {}',
    1)
t = t.replace(
    '            "video": video.exists(),\n'
    '            "size_mb": round(video.stat().st_size / 1048576, 2) if video.exists() else 0,',
    '            "video": video is not None,\n'
    '            "size_mb": round(video.stat().st_size / 1048576, 2) if video is not None else 0,',
    1)

if t == orig:
    print("⚠️ 没有任何替换生效")
else:
    p.write_text(t, encoding="utf-8")
    print("✅ 已替换")
    # 报告剩余
    left = [i + 1 for i, ln in enumerate(t.split("\n"))
            if 'chapter_%03d.mp4' in ln]
    print("  剩余 chapter_%03d.mp4 引用行号:", left)
