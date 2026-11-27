# -*- coding: utf-8 -*-
"""重写 _build_script，用 f-string 避免 % 冲突。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\plugins\scene3d\blender.py'
t = io.open(P, encoding='utf-8').read()

# 找到 _build_script 方法的起止
start = t.find('    def _build_script(self, scene, camera, spec, frames_dir):')
if start < 0:
    print("❌ 找不到 _build_script")
    sys.exit(1)

# 找下一个同级方法（4 空格缩进的 def）
end = len(t)
for m in re.finditer(r'\n    def ', t[start + 10:]):
    end = start + 10 + m.start() + 1
    break

print("替换范围: %d ~ %d" % (start, end))

NEW_FUNC = '''    def _build_script(self, scene, camera, spec, frames_dir):
        """生成在 Blender 里执行的 Python 脚本。

        用 f-string 拼接，避免 % 与脚本内内容冲突。
        """
        # 相机关键帧
        kf_lines = []
        for kf in camera.keyframes:
            f = int(kf["frame"])
            loc = kf["location"]
            rot = kf["rotation"]
            lens = float(kf.get("lens", 50))
            kf_lines.append(
                f"cam.location = ({loc[0]:.4f}, {loc[1]:.4f}, {loc[2]:.4f})"
            )
            kf_lines.append(
                f"cam.rotation_euler = ({rot[0]:.4f}, {rot[1]:.4f}, "
                f"{rot[2]:.4f})"
            )
            kf_lines.append(f"cam.data.lens = {lens:.2f}")
            kf_lines.append(
                f'cam.keyframe_insert("location", frame={f})')
            kf_lines.append(
                f'cam.keyframe_insert("rotation_euler", frame={f})')
            kf_lines.append(
                f'cam.data.keyframe_insert("lens", frame={f})')
            kf_lines.append("")

        kf_block = "\\n".join(kf_lines)

        frame_end = int(camera.duration_sec * camera.fps)
        out_dir_s = str(frames_dir).replace("\\\\", "/")

        script = f'''# -*- coding: utf-8 -*-
# 由 manju 自动生成
import bpy
import sys

cam_name = {scene.default_camera!r}
out_dir = {out_dir_s!r}
width, height = {spec.width}, {spec.height}
fps = {spec.fps}
samples = {spec.samples}
engine = {spec.engine!r}
transparent = {spec.transparent}
frame_end = {frame_end}

# ---------- 渲染设置 ----------
sc = bpy.context.scene
sc.render.engine = engine
sc.render.resolution_x = width
sc.render.resolution_y = height
sc.render.resolution_percentage = 100
sc.render.fps = fps
sc.render.film_transparent = transparent
sc.frame_start = 0
sc.frame_end = frame_end

# 输出 PNG 序列
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
sc.render.filepath = out_dir + "/frame_"

# 采样数
try:
    if "CYCLES" in engine:
        sc.cycles.samples = samples
    else:
        sc.eevee.taa_render_samples = samples
except Exception as e:
    print("[警告] 设置采样数失败:", e)

# ---------- 相机 ----------
cam = bpy.data.objects.get(cam_name) if cam_name else None
if cam is None:
    cam = bpy.context.scene.camera
if cam is None:
    print("[错误] 找不到相机")
    sys.exit(1)

print("[manju] 相机:", cam.name)

# ---------- 相机关键帧 ----------
{kf_block}

# ---------- 渲染 ----------
print("[manju] 开始渲染 {{}} 帧 -> {{}}".format(frame_end - sc.frame_start + 1, out_dir))
bpy.ops.render.render(animation=True)
print("[manju] 渲染完成")
'''

        return script


'''

t2 = t[:start] + NEW_FUNC + t[end:]
io.open(P, 'w', encoding='utf-8').write(t2)
print("✅ 已重写 _build_script")

import py_compile
try:
    py_compile.compile(P, doraise=True)
    print("✅ 语法通过")
except Exception as e:
    print("❌", e)
