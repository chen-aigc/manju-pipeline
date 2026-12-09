# -*- coding: utf-8 -*-
"""3D 渲染脚本生成：相机角度必须转成弧度。

为什么专门测：
    CameraPath 里存的是「角度」（90 = 正前方），而 Blender 的 rotation_euler 要弧度。
    早期直接把 90 写进脚本 = 90 弧度（≈5156°），相机看向随机方向，
    实测现象是「帧非透明占比从 27% 一路掉到 0」，整段渲染基本是空画面
    （2026-12-09 在 test_scene 上踩到，排查了一轮才定位到单位）。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")


def _build_script():
    from manju.core.extensions import CameraPath, RenderSpec, SceneAsset
    from manju.plugins.scene3d.blender import BlenderRenderer

    cam = CameraPath(name="test", fps=24, duration_sec=1.0)
    cam.add_keyframe(0, (0, -6, 0.8), (90, 0, 0), 35)
    cam.add_keyframe(23, (0, -3, 0.8), (90, 0, 0), 50)
    spec = RenderSpec(width=384, height=640, fps=24, samples=8,
                      engine="BLENDER_EEVEE", transparent=True)
    scene = SceneAsset(name="t", blend_path="x.blend")
    return BlenderRenderer()._build_script(scene, cam, spec, "/tmp/frames")


def test_camera_rotation_converted_to_radians():
    script = _build_script()
    # 90° = 1.570796 弧度；脚本里不应再出现 "rotation_euler = (90.0000, ...)"
    assert "rotation_euler = (1.570796" in script
    assert "rotation_euler = (90.0000" not in script


def test_camera_animation_cleared_and_linear():
    script = _build_script()
    # 场景相机可能自带运镜关键帧，先清掉，否则两套混在一起相机会飞走
    assert "animation_data_clear()" in script
    # 运镜用线性插值，避免 Bezier 缓动造成「先快后慢」
    assert "kp.interpolation = 'LINEAR'" in script
