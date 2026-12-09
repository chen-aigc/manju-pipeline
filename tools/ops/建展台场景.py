# -*- coding: utf-8 -*-
"""用 Blender Python 搭一个「极简展台」场景（米白空间 + 木质器物 + 柔和侧光）。

为什么用脚本搭而不是下载现成场景：
    下载的 .blend 机位/材质/灯光都是别人的，改起来比自己搭还慢；
    脚本搭可复现、可参数化，几十行就能出一个干净的产品级画面。

产物：assets/scenes/showcase.blend
运行：blender --background --python tools/ops/建展台场景.py
"""
import math
import sys
from pathlib import Path

import bpy

OUT = Path(__file__).resolve().parents[2] / "assets" / "scenes" / "showcase.blend"


def clear_scene():
    """清空默认场景（默认立方体/灯/相机都不要）。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_material(name, base_color, roughness=0.6, metallic=0.0, spec=0.4):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    # Blender 4.x 里叫 "Specular IOR Level"
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    elif "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = spec
    return mat


def add_plane(name, size, location, rotation, mat):
    bpy.ops.mesh.primitive_plane_add(size=size, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def add_cylinder(name, radius, depth, location, mat, vertices=64):
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth,
                                        location=location, vertices=vertices)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    return obj


def add_torus(name, location, rotation, major=0.55, minor=0.16, mat=None):
    bpy.ops.mesh.primitive_torus_add(location=location, rotation=rotation,
                                     major_radius=major, minor_radius=minor,
                                     major_segments=96, minor_segments=24)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_sphere(name, location, radius, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(location=location, radius=radius,
                                         segments=64, ring_count=32)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    return obj


def add_rock(name, location, mat):
    """低面数石头：icosphere 加随机位移，做出粗糙表面。"""
    bpy.ops.mesh.primitive_ico_sphere_add(location=location, subdivisions=2, radius=0.35)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (1.0, 0.8, 0.7)
    tex = bpy.data.textures.new("rock_tex", type="CLOUDS")
    tex.noise_scale = 0.35
    disp = obj.modifiers.new("disp", "DISPLACE")
    disp.texture = tex
    disp.strength = 0.12
    bpy.ops.object.modifier_apply(modifier="disp")
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    return obj


def add_area_light(name, location, rotation, energy, size, color=(1, 1, 1)):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = energy
    light.size = size
    light.color = color
    obj = bpy.data.objects.new(name, light)
    obj.location = location
    obj.rotation_euler = rotation
    bpy.context.collection.objects.link(obj)
    return obj


def main():
    clear_scene()
    sc = bpy.context.scene

    # ---------- 材质 ----------
    floor_mat = make_material("floor", (0.60, 0.58, 0.55), roughness=0.7)
    wall_mat = make_material("wall", (0.66, 0.64, 0.61), roughness=0.9)
    stand_mat = make_material("stand", (0.76, 0.74, 0.70), roughness=0.5)
    wood_mat = make_material("wood", (0.42, 0.26, 0.16), roughness=0.45)
    ceramic_mat = make_material("ceramic", (0.95, 0.95, 0.93), roughness=0.12)
    rock_mat = make_material("rock", (0.24, 0.23, 0.22), roughness=0.92)

    # ---------- 空间：地面 + 背板 ----------
    add_plane("Floor", size=24, location=(0, 0, 0), rotation=(0, 0, 0), mat=floor_mat)
    add_plane("BackWall", size=24, location=(0, 5.0, 6.0),
              rotation=(math.radians(90), 0, 0), mat=wall_mat)

    # ---------- 展台 ----------
    add_cylinder("Stand", radius=1.35, depth=0.28, location=(0, 0, 0.14), mat=stand_mat)

    # ---------- 器物：木环 + 白瓷球 + 石头 ----------
    add_torus("WoodRing", location=(0.0, 0.0, 0.62),
              rotation=(math.radians(74), 0, math.radians(24)),
              major=0.52, minor=0.15, mat=wood_mat)
    add_sphere("CeramicBall", location=(-0.62, 0.28, 0.52), radius=0.34, mat=ceramic_mat)
    add_rock("Stone", location=(0.66, -0.30, 0.42), mat=rock_mat)

    # ---------- 灯光：主光（左上）+ 补光（右）+ 顶部轮廓 ----------
    add_area_light("KeyLight", location=(-3.2, -3.6, 4.6),
                   rotation=(math.radians(42), 0, math.radians(-38)),
                   energy=760, size=2.2, color=(1.0, 0.97, 0.92))
    add_area_light("FillLight", location=(3.6, -2.4, 2.4),
                   rotation=(math.radians(62), 0, math.radians(52)),
                   energy=95, size=3.6, color=(0.92, 0.95, 1.0))
    add_area_light("RimLight", location=(0.6, 3.2, 5.4),
                   rotation=(math.radians(120), 0, 0),
                   energy=320, size=2.4, color=(1.0, 1.0, 1.0))

    # ---------- 相机（初始机位；运镜由管线渲染时覆盖） ----------
    cam_data = bpy.data.cameras.new("ShowcaseCamera")
    cam_data.lens = 55
    cam = bpy.data.objects.new("ShowcaseCamera", cam_data)
    cam.location = (0.0, -4.2, 1.65)
    cam.rotation_euler = (math.radians(82), 0, 0)
    bpy.context.collection.objects.link(cam)
    sc.camera = cam

    # 景深：对焦在展台上的木环，f/2.8 轻微虚化（EEVEE 也支持）
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 4.4
    cam_data.dof.aperture_fstop = 2.4

    # ---------- 渲染设置 ----------
    sc.render.engine = "BLENDER_EEVEE_NEXT"
    try:
        sc.eevee.taa_render_samples = 64
    except Exception as exc:  # noqa: BLE001
        print("[警告] EEVEE 采样设置失败:", exc)
    sc.render.resolution_x = 1080
    sc.render.resolution_y = 1920
    sc.render.film_transparent = False
    sc.render.fps = 24
    sc.frame_start = 1
    sc.frame_end = 73

    # 色彩：AgX 更接近现代渲染观感；找不到就退回 Filmic
    try:
        sc.view_settings.view_transform = "AgX"
    except Exception:  # noqa: BLE001
        try:
            sc.view_settings.view_transform = "Filmic"
        except Exception:  # noqa: BLE001
            pass
    sc.view_settings.look = "None"

    # 世界环境：浅浅的暖灰，避免纯黑背景
    world = bpy.data.worlds.new("ShowcaseWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.55, 0.54, 0.52, 1.0)
    bg.inputs[1].default_value = 0.35
    sc.world = world

    OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT))
    print("SAVED", OUT)
    print("OBJECTS", [o.name for o in bpy.data.objects])


if __name__ == "__main__":
    main()
