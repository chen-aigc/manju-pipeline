# -*- coding: utf-8 -*-
"""修「nvenc 卡住导致任务看起来死掉」。

现象：
    40 镜任务跑到 edit 阶段就没动静了，成片生成不出来，
    但进程 CPU 一直在烧，也没有报错。

根因：
    best_encoder() 只检查 ffmpeg 编译时**有没有** h264_nvenc
    （`ffmpeg -encoders` 的列表里有没有这一项），
    不检查运行时**能不能用**。

    这台机器 h264_nvenc 在列表里，但实际编码时直接卡住：
    不报错、不出数据、CPU 空转。ffmpeg 命令是

        ffmpeg -i silent.mp4 -vf "curves=...,colorbalance=..." -c:v h264_nvenc ...

    要等 _run(timeout=600) 的 10 分钟超时才抛异常，
    然后 fallback 到 libx264 重跑 —— 于是一个 40 镜的成片要 10 分钟起步。

修法：
    1. apply_grade 的 ffmpeg 超时从 600 秒降到 90 秒
       （正常编码 40 镜 1080p 也就几十秒，90 秒还没结果肯定是卡了）
    2. nvenc 失败一次就全局记住，后续直接用 libx264
       （不然每个镜头都要卡一次 90 秒）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\video.py")
t = P.read_text(encoding="utf-8")
n = 0

# ---------- 1. best_encoder 加「运行时坏了就降级」 ----------
OLD = '''def best_encoder():
    global _encoder_cache
    if _encoder_cache:
        return _encoder_cache
    exe = ffmpeg_path()'''
NEW = '''def best_encoder():
    global _encoder_cache, _nvenc_broken
    # nvenc 在运行时卡过一次就永久降级。
    # 光看 `ffmpeg -encoders` 列表不够：编码器在列表里不代表这台机器能用。
    if _nvenc_broken:
        return "libx264"
    if _encoder_cache:
        return _encoder_cache
    exe = ffmpeg_path()'''

if "def best_encoder():" in t and "_nvenc_broken" not in t:
    t = t.replace(OLD, NEW, 1)
    n += 1
    print("  ✅ best_encoder 加降级判断")
else:
    print("  ⚠️ best_encoder 没匹配到")

# ---------- 2. 加全局标记 ----------
OLD2 = "_encoder_cache = None"
NEW2 = '''_encoder_cache = None
# nvenc 在这台机器上是否被证实不可用（卡死过 / 报过不支持）
_nvenc_broken = False'''
if "_encoder_cache = None" in t and "_nvenc_broken = False" not in t:
    t = t.replace(OLD2, NEW2, 1)
    n += 1
    print("  ✅ 加 _nvenc_broken 标记")
else:
    print("  ⚠️ 标记没加上")

# ---------- 3. apply_grade：缩短超时 + 失败标记 ----------
OLD3 = '''    enc = best_encoder()
    cmd = [ffmpeg_path(), "-y", "-i", str(src),
           "-vf", vf + ",format=yuv420p",
           "-c:v", enc, "-pix_fmt", "yuv420p",
           "-preset", "fast", "-crf", "19",
           "-an", str(dst)]
    try:
        _run(cmd)
    except Exception:  # noqa: BLE001
        # 某些滤镜输出格式 NVENC 不认，退回 CPU 编码
        cmd[cmd.index(enc)] = "libx264"
        _run(cmd)
    return dst'''

NEW3 = '''    global _nvenc_broken

    enc = best_encoder()
    cmd = [ffmpeg_path(), "-y", "-i", str(src),
           "-vf", vf + ",format=yuv420p",
           "-c:v", enc, "-pix_fmt", "yuv420p",
           "-preset", "fast", "-crf", "19",
           "-an", str(dst)]
    # 超时给 90 秒：正常的 40 镜装调色几十秒就够，
    # 90 秒还没出结果说明编码器卡住了，赶紧切 CPU 别干等 10 分钟。
    try:
        _run(cmd, timeout=90)
    except Exception:  # noqa: BLE001
        if enc == "h264_nvenc":
            # 记住这次失败：后面所有镜头直接用 libx264，不再每个卡 90 秒
            _nvenc_broken = True
            print("[视频] nvenc 编码失败，后续改用 libx264（CPU）")
        # 某些滤镜输出格式 NVENC 不认，退回 CPU 编码
        cmd[cmd.index(enc)] = "libx264"
        _run(cmd)
    return dst'''

if OLD3 in t:
    t = t.replace(OLD3, NEW3, 1)
    n += 1
    print("  ✅ apply_grade 缩短超时 + 失败降级")
else:
    print("  ⚠️ apply_grade 没匹配到")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)
