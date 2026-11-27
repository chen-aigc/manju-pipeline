# -*- coding: utf-8 -*-
"""本地能力全面盘点。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import os
import shutil
from pathlib import Path

from manju import config
from manju.plugins import registry

registry.load_all(force=True)
snap = registry.registry_snapshot()

print("=" * 74)
print("本地能力盘点")
print("=" * 74)
print()

# ================================================================
# 1. 每个能力类别的当前状态
# ================================================================
print("1. 引擎配置与实际可用性")
print("-" * 74)
print()

KINDS = [
    ('script', 'SCRIPT_PROVIDER', '写剧本'),
    ('image', 'IMAGE_PROVIDER', '出图'),
    ('video', 'VIDEO_PROVIDER', '出视频'),
    ('tts', 'TTS_PROVIDER', '配音'),
    ('bgm', 'BGM_PROVIDER', '配乐'),
    ('edit', 'EDIT_PROVIDER', '剪辑'),
    ('log', 'LOG_PROVIDER', '日志'),
    ('scene3d', 'SCENE3D_PROVIDER', '3D'),
    ('radio', 'RADIO_PROVIDER', '电台'),
]

for kind, key, label in KINDS:
    cur = getattr(config, key, '')
    plugins = snap.get(kind, [])

    # 检查当前是否可用
    status = '?'
    detail = ''
    try:
        cls = registry.get_class(kind, cur)
        if cls:
            inst = cls()
            ok = inst.available()
            status = 'OK' if ok else 'NO'
            if not ok:
                detail = '不可用'
        else:
            status = 'MISS'
            detail = '插件不存在'
    except Exception as e:
        status = 'ERR'
        detail = str(e)[:40]

    # 检查其他可用插件
    others = []
    for name in plugins:
        if name == cur:
            continue
        try:
            c2 = registry.get_class(kind, name)
            if c2 and c2().available():
                others.append(name)
        except Exception:
            pass

    mark = {'OK': '✅', 'NO': '❌', 'MISS': '❌', 'ERR': '⚠️'}.get(status, '?')
    print("  %s %-6s %-12s %s" % (mark, label, cur, detail))
    if others:
        print("        其他可用: %s" % ', '.join(others[:6]))

print()

# ================================================================
# 2. 外部工具
# ================================================================
print("2. 外部工具")
print("-" * 74)
print()

tools = [
    ('ffmpeg', 'ffmpeg', '视频剪辑 / 混音'),
    ('ffprobe', 'ffprobe', '时长探测'),
    ('blender', 'blender.exe', '3D 渲染'),
    ('python', 'python.exe', '运行时'),
]

for name, exe, desc in tools:
    p = shutil.which(exe)
    if not p and name == 'blender':
        # 找便携版
        import glob
        cands = glob.glob(
            r'D:\deepseek文件区\manju\_tools\blender\**\blender.exe',
            recursive=True)
        cands += glob.glob(
            r'C:\Program Files\Blender Foundation\**\blender.exe',
            recursive=True)
        p = cands[0] if cands else None

    if p:
        print("  ✅ %-10s %-12s %s" % (name, '已装', desc))
        print("     %s" % str(p)[:70])
    else:
        print("  ❌ %-10s %-12s %s" % (name, '未装', desc))

print()

# ================================================================
# 3. 本地模型 / 服务
# ================================================================
print("3. 本地服务")
print("-" * 74)
print()

import urllib.request

def check_url(url, name, timeout=2):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False

comfy = getattr(config, 'COMFY_URL', '') or getattr(
    config, 'COMFY_HOST', '') or 'http://127.0.0.1:8188'

if check_url(comfy.rstrip('/') + '/system_stats', 'ComfyUI'):
    print("  ✅ ComfyUI    %s" % comfy)
else:
    print("  ❌ ComfyUI    %s  （未启动）" % comfy)

# SD WebUI
if check_url('http://127.0.0.1:7860/sdapi/v1/sd-models', 'SD WebUI'):
    print("  ✅ SD WebUI   http://127.0.0.1:7860")
else:
    print("  ❌ SD WebUI   http://127.0.0.1:7860  （未启动）")

# Ollama
if check_url('http://127.0.0.1:11434/api/tags', 'Ollama'):
    print("  ✅ Ollama     http://127.0.0.1:11434")
else:
    print("  ❌ Ollama     未启动")

print()

# ================================================================
# 4. 已产出的素材
# ================================================================
print("4. 现有产出")
print("-" * 74)
print()

proj = Path(config.PROJECTS_DIR) / '断剑月白' / 'chapter_001'
if proj.exists():
    # 图片
    imgs = sorted((proj / 'images').glob('shot_*.png')) \
        if (proj / 'images').exists() else []
    valid_imgs = []
    for p in imgs:
        sz = p.stat().st_size
        if sz > 10000:
            valid_imgs.append((p, sz))
    print("  图片: %d 张有效 / %d 张总计" % (len(valid_imgs), len(imgs)))
    for p, sz in valid_imgs:
        print("         %-14s %6.0f KB" % (p.name, sz / 1024))

    # 视频
    vids = sorted((proj / 'videos').glob('*.mp4')) \
        if (proj / 'videos').exists() else []
    print("  视频: %d 个" % len(vids))

    # 音频
    auds = sorted((proj / 'audio').glob('*.mp3')) \
        if (proj / 'audio').exists() else []
    print("  音频: %d 个" % len(auds))

    # 成片
    finals = list(proj.glob('*.mp4'))
    print("  成片: %d 个" % len(finals))
    for f in finals:
        print("         %-20s %.1f MB" % (f.name, f.stat().st_size / 1e6))

    # 3D
    d3 = proj / '3d'
    if d3.exists():
        n = len(list(d3.rglob('*.png')))
        print("  3D 帧: %d 张" % n)

    # 台电
    rd = proj / 'radio'
    if rd.exists():
        n = len(list(rd.rglob('*.mp3')))
        print("  电台音频: %d 个" % n)
else:
    print("  项目目录不存在")

print()

# ================================================================
# 5. 云端配置
# ================================================================
print("5. 云端配置")
print("-" * 74)
print()

cloud = [
    ('ARK_API_KEY（方舟）', getattr(config, 'ARK_API_KEY', ''),
     '文本/图像/视频'),
    ('VOLC_TTS_TOKEN（语音）', getattr(config, 'VOLC_TTS_TOKEN', ''),
     '配音'),
    ('DEEPSEEK_KEY', getattr(config, 'LLM_API_KEY', ''), '写剧本'),
    ('KLING_API_KEY', getattr(config, 'KLING_API_KEY', ''), '可灵视频'),
]

for name, val, use in cloud:
    if val:
        print("  ✅ %-24s %s...%s  （%s）"
              % (name, val[:8], val[-4:], use))
    else:
        print("  ❌ %-24s <空>  （%s）" % (name, use))

print()

# ================================================================
# 6. 磁盘
# ================================================================
print("6. 磁盘")
print("-" * 74)
print()
for drive in ('C:', 'D:'):
    try:
        u = shutil.disk_usage(drive + '\\')
        print("  %s  已用 %.0f GB / 共 %.0f GB  剩余 %.0f GB"
              % (drive, u.used / 1e9, u.total / 1e9, u.free / 1e9))
    except Exception:
        pass

# 项目大小
pdir = Path(config.PROJECTS_DIR)
if pdir.exists():
    total = sum(f.stat().st_size for f in pdir.rglob('*') if f.is_file())
    print("  项目数据: %.0f MB" % (total / 1e6))

# Blender
bdir = Path(r'D:\deepseek文件区\manju\_tools\blender')
if bdir.exists():
    total = sum(f.stat().st_size for f in bdir.rglob('*') if f.is_file())
    print("  Blender:  %.0f MB" % (total / 1e6))

print()
print("=" * 74)
