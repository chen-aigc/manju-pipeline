# -*- coding: utf-8 -*-
"""测试 3D 占位渲染 + 电台渲染。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import shutil
import tempfile
from pathlib import Path

from manju.core.extensions import (
    CameraPath, RadioScript, RenderSpec, SceneAsset,
)

TMP = Path(tempfile.mkdtemp(prefix="ext_test_"))
print("测试目录:", TMP)
print()

# ================================================================
# 1. 3D 占位渲染
# ================================================================
print("=" * 70)
print("1. 3D 占位渲染")
print("=" * 70)

from manju.plugins import registry
from manju.plugins.scene3d.blender import Placeholder3D

scene = SceneAsset(name="test_scene", blend_path=str(TMP / "fake.blend"))
camera = CameraPath(name="pan", fps=12, duration_sec=2.0)
camera.add_keyframe(0, (0, 0, 5))
camera.add_keyframe(24, (2, 0, 5))

spec = RenderSpec(width=320, height=568, fps=12, samples=8,
                  engine="BLENDER_EEVEE", transparent=True)

pv = Placeholder3D()
print("  available:", pv.available())

out_dir = TMP / "3d_out"
res = pv.render(scene, camera, spec, out_dir)

print("  帧数:", res.data.get("frames"))
print("  时长:", res.duration, "秒")
print("  目录:", res.frames_dir)

frames = sorted(res.frames_dir.glob("*.png")) if res.frames_dir else []
print("  实际文件数:", len(frames))
if frames:
    from PIL import Image
    img = Image.open(frames[0])
    print("  首帧尺寸:", img.size, "模式:", img.mode)

# ================================================================
# 2. 电台渲染
# ================================================================
print()
print("=" * 70)
print("2. 电台渲染")
print("=" * 70)

from manju.plugins.radio.simple import SimpleRadio

script = RadioScript(
    title="测试电台",
    host="主播",
    voice="zh-CN-XiaoxiaoNeural",
    bgm_volume=0.2,
)
script.add("speech", "欢迎收听今天的节目。")
script.add("silence", duration=0.5)
script.add("speech", "今天我们聊聊 AI 内容生产。")

print("  段数:", len(script.segments))
print("  预估时长: %.1f 秒" % script.total_duration_estimate())

pr = SimpleRadio()
print("  available:", pr.available())

radio_out = TMP / "radio_out"
try:
    res2 = pr.render(script, radio_out)
    print("  输出音频:", res2.audio)
    print("  字幕:", res2.subtitle)
    print("  实际时长:", res2.duration, "秒")
    if res2.audio and Path(res2.audio).exists():
        print("  文件大小: %.1f KB"
              % (Path(res2.audio).stat().st_size / 1024))
    if res2.subtitle and Path(res2.subtitle).exists():
        srt = Path(res2.subtitle).read_text(encoding="utf-8")
        print("  字幕内容:")
        for line in srt.split("\n")[:8]:
            print("    " + line)
except Exception as e:
    print("  ❌ 失败:", type(e).__name__, e)

print()
print("=" * 70)
print("完成，目录:", TMP)
print("=" * 70)
