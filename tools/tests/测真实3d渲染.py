# -*- coding: utf-8 -*-
"""测试真实的 Blender 3D 渲染。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import shutil
import tempfile
from pathlib import Path

from manju import config

# 配置 Blender 路径
config.BLENDER_EXE = (
    r'D:\deepseek文件区\manju\_tools\blender\blender-4.2.9-windows-x64\blender.exe')

from manju.core.extensions import CameraPath, RenderSpec, SceneAsset
from manju.plugins.scene3d.blender import BlenderRenderer

scene_file = Path(r'D:\deepseek文件区\manju\assets\scenes\test_scene.blend')
if not scene_file.exists():
    print("❌ 场景文件不存在:", scene_file)
    sys.exit(1)

print("=" * 70)
print("Blender 3D 渲染测试")
print("=" * 70)
print()
print("场景:", scene_file)
print("大小: %.1f KB" % (scene_file.stat().st_size / 1024))
print()

scene = SceneAsset(name="test_scene", blend_path=str(scene_file),
                   default_camera="TestCamera")

camera = CameraPath(name="orbit", fps=12, duration_sec=1.0)
# 相机绕立方体转一点
camera.add_keyframe(0, (5, -5, 3), (1.1, 0, 0.79), 50)
camera.add_keyframe(12, (4, -6, 3), (1.1, 0, 0.6), 50)

spec = RenderSpec(width=320, height=568, fps=12, samples=16,
                  engine="BLENDER_EEVEE", transparent=True)

out_dir = Path(tempfile.mkdtemp(prefix="blender_test_"))
print("输出目录:", out_dir)
print()

pv = BlenderRenderer()
print("available:", pv.available())
print("engine:", spec.engine)
print("分辨率: %dx%d" % spec.size())
print("帧数: %d" % int(camera.duration_sec * camera.fps))
print()

try:
    res = pv.render(scene, camera, spec, out_dir)
    print()
    print("=" * 70)
    print("✅ 渲染成功")
    print("=" * 70)
    print("帧数:", res.data.get("frames"))
    print("耗时: %.1f 秒" % res.data.get("elapsed", 0))
    print("引擎:", res.data.get("engine"))
    print("输出目录:", res.frames_dir)

    frames = sorted(res.frames_dir.glob("*.png")) if res.frames_dir else []
    print("实际文件数:", len(frames))
    if frames:
        from PIL import Image
        img = Image.open(frames[0])
        print("首帧: %s 模式=%s 大小=%.1fKB"
              % (img.size, img.mode, frames[0].stat().st_size / 1024))
        print("末帧:", frames[-1].name)
except Exception as exc:
    print()
    print("=" * 70)
    print("❌ 渲染失败")
    print("=" * 70)
    print(type(exc).__name__, exc)
    log = out_dir / "render.log"
    if log.exists():
        content = log.read_text(encoding="utf-8", errors="replace")
        print()
        print("日志尾部:")
        print(content[-1500:])
