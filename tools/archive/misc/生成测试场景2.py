# -*- coding: utf-8 -*-
"""生成测试用 .blend 场景（用 bpy.data 直接建对象，避免 ops 上下文问题）。"""
import glob
import os
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BLENDER_SCRIPT = r'''
import bpy
import math
import sys

out_path = sys.argv[sys.argv.index("--") + 1]

# 清空
bpy.ops.wm.read_factory_settings(use_empty=True)

# ---------- 立方体 ----------
mesh = bpy.data.meshes.new("CubeMesh")
cube = bpy.data.objects.new("TestCube", mesh)
bpy.context.scene.collection.objects.link(cube)
# 手动建立方体顶点/面
import bmesh
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=2.0)
bm.to_mesh(mesh)
bm.free()

# 材质
mat = bpy.data.materials.new("RedMat")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.85, 0.25, 0.25, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.4
mesh.materials.append(mat)

# ---------- 相机 ----------
cam_data = bpy.data.cameras.new("TestCameraData")
cam_data.lens = 50
cam = bpy.data.objects.new("TestCamera", cam_data)
cam.location = (5.0, -5.0, 3.0)
cam.rotation_euler = (math.radians(63), 0, math.radians(45))
bpy.context.scene.collection.objects.link(cam)
bpy.context.scene.camera = cam

# ---------- 灯光 ----------
light_data = bpy.data.lights.new("SunData", type="SUN")
light_data.energy = 4.0
light = bpy.data.objects.new("TestLight", light_data)
light.location = (4, -4, 8)
light.rotation_euler = (math.radians(40), 0, math.radians(30))
bpy.context.scene.collection.objects.link(light)

# ---------- 渲染设置 ----------
sc = bpy.context.scene
# 自动选可用引擎
items = [i.identifier for i in
         bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
eng = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in items else "BLENDER_EEVEE"
sc.render.engine = eng
sc.render.resolution_x = 540
sc.render.resolution_y = 960
sc.render.fps = 24

# ---------- 保存 ----------
bpy.ops.wm.save_as_mainfile(filepath=out_path)

print("[生成] 已保存:", out_path)
print("[生成] 引擎:", eng)
print("[生成] 对象:", [(o.name, o.type) for o in bpy.data.objects])
'''


def main():
    candidates = []
    for pattern in (
        r"D:\deepseek文件区\manju\_tools\blender\**\blender.exe",
        r"C:\Program Files\Blender Foundation\**\blender.exe",
    ):
        candidates.extend(glob.glob(pattern, recursive=True))

    blender = next((c for c in candidates if os.path.isfile(c)), None)
    if not blender:
        print("❌ 找不到 blender.exe")
        return 1
    print("✅ Blender:", blender)

    out_dir = Path(r"D:\deepseek文件区\manju\assets\scenes")
    out_dir.mkdir(parents=True, exist_ok=True)
    blend_path = out_dir / "test_scene.blend"

    # 删旧文件
    if blend_path.exists():
        blend_path.unlink()

    tmp = out_dir / "_make.py"
    tmp.write_text(BLENDER_SCRIPT, encoding="utf-8")

    print("生成场景...")
    proc = subprocess.run(
        [blender, "--background", "--python", str(tmp),
         "--python-exit-code", "1", "--", str(blend_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300)

    print("退出码:", proc.returncode)
    for line in (proc.stdout or "").split("\n"):
        if "[生成]" in line or "Error" in line or "错误" in line:
            print("  ", line)
    if proc.returncode != 0:
        print("stderr:", (proc.stderr or "")[-800:])
        return 1

    if blend_path.exists():
        print("✅ 场景: %s (%.1f KB)"
              % (blend_path, blend_path.stat().st_size / 1024))
    else:
        print("❌ 文件未生成")
        return 1

    tmp.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
