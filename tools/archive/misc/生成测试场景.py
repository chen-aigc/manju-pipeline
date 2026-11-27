# -*- coding: utf-8 -*-
"""生成一个最小可用的测试 .blend 场景（用 Blender 自带的 Python）。

场景内容：
    - 一个立方体
    - 一个相机（对准立方体）
    - 一个灯光

用途：验证 3D 渲染管线能跑通。
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

BLENDER_SCRIPT = '''
import bpy
import sys

out_path = sys.argv[-1]

# 清空场景
bpy.ops.wm.read_factory_settings(use_empty=True)

# 立方体
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
cube = bpy.context.active_object
cube.name = "TestCube"

# 材质
mat = bpy.data.materials.new(name="RedMat")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.8, 0.2, 0.2, 1.0)
cube.data.materials.append(mat)

# 相机
bpy.ops.object.camera_add(location=(5, -5, 3), rotation=(1.1, 0, 0.79))
cam = bpy.context.active_object
cam.name = "TestCamera"
bpy.context.scene.camera = cam

# 灯光
bpy.ops.object.light_add(type="SUN", location=(3, -3, 8))
light = bpy.context.active_object
light.data.energy = 3.0
light.name = "TestLight"

# 渲染设置
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x = 540
sc.render.resolution_y = 960
sc.render.fps = 24

# 保存
bpy.ops.wm.save_as_mainfile(filepath=out_path)
print("[生成] 已保存:", out_path)
print("[生成] 相机:", cam.name)
print("[生成] 物体数:", len(bpy.data.objects))
'''


def main():
    import glob
    import os
    import subprocess
    from pathlib import Path

    # 找 blender.exe
    candidates = []
    for pattern in (
        r"D:\deepseek文件区\manju\_tools\blender\**\blender.exe",
        r"C:\Program Files\Blender Foundation\**\blender.exe",
    ):
        candidates.extend(glob.glob(pattern, recursive=True))

    blender = None
    for c in candidates:
        if os.path.isfile(c):
            blender = c
            break

    if not blender:
        print("❌ 找不到 blender.exe")
        print("   已找的路径:")
        for c in candidates[:5]:
            print("     ", c)
        return 1

    print("✅ Blender:", blender)

    # 输出目录
    out_dir = Path(r"D:\deepseek文件区\manju\assets\scenes")
    out_dir.mkdir(parents=True, exist_ok=True)
    blend_path = out_dir / "test_scene.blend"

    # 写临时脚本
    tmp_script = out_dir / "_make_scene.py"
    tmp_script.write_text(BLENDER_SCRIPT, encoding="utf-8")

    print("生成场景...")
    proc = subprocess.run(
        [blender, "--background", "--python", str(tmp_script),
         "--python-exit-code", "1", "--", str(blend_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300)

    print("退出码:", proc.returncode)
    if proc.stdout:
        for line in proc.stdout.split("\n"):
            if "[生成]" in line or "Error" in line:
                print("  ", line)
    if proc.returncode != 0:
        print("stderr:", (proc.stderr or "")[-800:])
        return 1

    if blend_path.exists():
        print("✅ 场景已生成: %s (%.1f KB)"
              % (blend_path, blend_path.stat().st_size / 1024))
    else:
        print("❌ 场景文件未生成")
        return 1

    # 清理临时脚本
    try:
        tmp_script.unlink()
    except OSError:
        pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
