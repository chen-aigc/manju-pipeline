# -*- coding: utf-8 -*-
"""3D 插件离线单测：blender（探测/渲染/脚本生成）与 placeholder。

为什么单独成文件：
    blender 插件通过 subprocess 调真实 Blender，测试里绝对不能真的起进程。
    这里所有 subprocess.run 都换成替身，渲染结果用 tmp_path 下的小 PNG 模拟；
    占位渲染器本身只用 Pillow，直接在小尺寸上跑，不碰 Blender。
"""
import builtins
import glob
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from manju import config
from manju.core.extensions import CameraPath, RenderSpec, SceneAsset
from manju.plugins.base import ProviderError
from manju.plugins.scene3d import blender as blender_mod
from manju.plugins.scene3d.blender import BlenderRenderer, Placeholder3D


# --------------------------------------------------------------------------- 公共构造
def _scene(tmp_path, create=True, camera="MainCam"):
    blend = tmp_path / "scene.blend"
    if create:
        blend.write_bytes(b"BLEND")
    return SceneAsset(name="s", blend_path=str(blend), default_camera=camera)


def _camera(fps=24, duration=1.0):
    cam = CameraPath(name="cam", fps=fps, duration_sec=duration)
    cam.add_keyframe(0, (0, -6, 0.8), (90, 0, 0), 35)
    cam.add_keyframe(int(fps * duration), (0, -3, 0.8), (90, 0, 0), 50)
    return cam


def _spec(**kwargs):
    base = {
        "width": 64, "height": 96, "fps": 24, "samples": 8,
        "engine": "BLENDER_EEVEE", "transparent": True,
    }
    base.update(kwargs)
    return RenderSpec(**base)


def _write_pngs(frames_dir, count=3):
    frames_dir.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        Image.new("RGBA", (16, 16), (10, 20, 30, 255)).save(
            frames_dir / f"frame_{i:04d}.png")


# --------------------------------------------------------------------------- 可执行文件探测
class TestBlenderExe:
    def test_config_exe_that_exists_wins(self, tmp_path, monkeypatch):
        exe = tmp_path / "blender.exe"
        exe.write_bytes(b"fake")
        monkeypatch.setattr(config, "BLENDER_EXE", str(exe))
        p = BlenderRenderer({})
        assert p._exe() == str(exe)
        assert p.available() is True

    def test_config_exe_missing_falls_back_to_path(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "BLENDER_EXE", str(tmp_path / "missing.exe"))
        monkeypatch.setattr(glob, "glob", lambda *a, **k: [])
        monkeypatch.setattr("shutil.which", lambda name: "/fake/bin/blender")
        assert BlenderRenderer({})._exe() == "/fake/bin/blender"

    def test_winget_install_is_found(self, tmp_path, monkeypatch):
        exe = (tmp_path / "Microsoft" / "WinGet" / "Packages"
               / "BlenderFoundation.Blender_abc" / "Blender" / "blender.exe")
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"fake")
        monkeypatch.setattr(config, "BLENDER_EXE", "")
        monkeypatch.setattr("shutil.which", lambda name: None)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        assert BlenderRenderer({})._exe() == str(exe)

    def test_portable_glob_fallback(self, monkeypatch):
        monkeypatch.setattr(config, "BLENDER_EXE", "")
        monkeypatch.setattr("shutil.which", lambda name: None)
        monkeypatch.setenv("LOCALAPPDATA", "")
        seen = []

        def fake_glob(pattern, recursive=False):
            seen.append((pattern, recursive))
            return ["/fake/portable/blender.exe"]

        monkeypatch.setattr(glob, "glob", fake_glob)
        assert BlenderRenderer({})._exe() == "/fake/portable/blender.exe"
        assert seen and seen[0][1] is True

    def test_no_candidate_returns_empty(self, monkeypatch):
        monkeypatch.setattr(config, "BLENDER_EXE", "")
        monkeypatch.setattr("shutil.which", lambda name: None)
        monkeypatch.setenv("LOCALAPPDATA", "")
        monkeypatch.setattr(glob, "glob", lambda *a, **k: [])
        p = BlenderRenderer({})
        assert p._exe() == ""
        assert p.available() is False


# --------------------------------------------------------------------------- 引擎探测
class TestSupportedEngines:
    def test_no_exe_returns_empty(self, monkeypatch):
        monkeypatch.setattr(BlenderRenderer, "_exe", lambda self: "")
        assert BlenderRenderer({}).supported_engines() == []

    def test_parses_engines_line_from_stdout(self, monkeypatch):
        captured = {}

        def fake_run(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            return SimpleNamespace(
                stdout='noise\nENGINES=["BLENDER_EEVEE_NEXT", "CYCLES"]\nmore',
                stderr="", returncode=0)

        monkeypatch.setattr(BlenderRenderer, "_exe", lambda self: "/fake/blender")
        monkeypatch.setattr(blender_mod.subprocess, "run", fake_run)
        engines = BlenderRenderer({}).supported_engines()
        assert engines == ["BLENDER_EEVEE_NEXT", "CYCLES"]
        assert captured["cmd"][0] == "/fake/blender"
        assert captured["cmd"][1:3] == ["--background", "--python-expr"]
        assert "ENGINES=" in captured["cmd"][3]
        assert captured["kwargs"] == {
            "capture_output": True, "text": True, "encoding": "utf-8",
            "errors": "replace", "timeout": 60}

    @pytest.mark.parametrize("stdout", ["no engines here", "ENGINES=not-json"])
    def test_missing_or_bad_engines_falls_back(self, monkeypatch, stdout):
        monkeypatch.setattr(BlenderRenderer, "_exe", lambda self: "/fake/blender")
        monkeypatch.setattr(
            blender_mod.subprocess, "run",
            lambda *a, **k: SimpleNamespace(stdout=stdout, stderr="", returncode=0))
        assert BlenderRenderer({}).supported_engines() == [
            "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH", "CYCLES"]

    def test_subprocess_error_falls_back(self, monkeypatch):
        monkeypatch.setattr(BlenderRenderer, "_exe", lambda self: "/fake/blender")

        def boom(*a, **k):
            raise OSError("cannot exec")

        monkeypatch.setattr(blender_mod.subprocess, "run", boom)
        assert BlenderRenderer({}).supported_engines() == [
            "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH", "CYCLES"]


# --------------------------------------------------------------------------- 场景列表
class TestListScenes:
    def test_none_or_missing_dir(self, tmp_path):
        p = BlenderRenderer({})
        assert p.list_scenes(None) == []
        assert p.list_scenes(tmp_path / "missing") == []

    def test_lists_blend_files_recursively(self, tmp_path):
        (tmp_path / "a.blend").write_bytes(b"x" * (1024 * 1024))
        nested = tmp_path / "sub"
        nested.mkdir()
        (nested / "b.blend").write_bytes(b"yy")
        (tmp_path / "ignore.txt").write_text("x", encoding="utf-8")
        out = BlenderRenderer({}).list_scenes(tmp_path)
        by_name = {d["name"]: d for d in out}
        assert set(by_name) == {"a", "b"}
        assert by_name["a"]["size_mb"] == 1.0
        assert by_name["b"]["size_mb"] == 0.0
        assert by_name["a"]["path"] == str(tmp_path / "a.blend")
        assert by_name["b"]["path"] == str(nested / "b.blend")


# --------------------------------------------------------------------------- 渲染
class _RenderEnv:
    """把渲染成功路径的公共 mock 收在一处，避免每个用例重复五行。"""

    def __init__(self, monkeypatch, tmp_path, supported=None):
        self.exe = tmp_path / "blender.exe"
        self.out = tmp_path / "out"
        self.blend = tmp_path / "scene.blend"
        self.blend.write_bytes(b"BLEND")
        self.cmd = None
        self.kwargs = None
        self.result = SimpleNamespace(returncode=0, stdout="render ok", stderr="")
        self.write_frames = True

        def fake_run(cmd, **kwargs):
            self.cmd = cmd
            self.kwargs = kwargs
            if self.write_frames:
                script = Path(cmd[cmd.index("--python") + 1])
                _write_pngs(script.parent / "frames")
            return self.result

        monkeypatch.setattr(BlenderRenderer, "_exe", lambda self2: str(self.exe))
        monkeypatch.setattr(
            BlenderRenderer, "supported_engines",
            lambda self2: supported or ["BLENDER_EEVEE", "CYCLES"])
        monkeypatch.setattr(blender_mod.subprocess, "run", fake_run)

    def render(self, spec=None, camera=None, scene=None):
        scene = scene or SceneAsset(name="s", blend_path=str(self.blend),
                                    default_camera="MainCam")
        return BlenderRenderer({}).render(
            scene, camera or _camera(), spec or _spec(), self.out)


class TestBlenderRender:
    def test_render_success_and_engine_compat(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path,
                         supported=["BLENDER_EEVEE_NEXT", "CYCLES"])
        # 旧引擎名要自动映射到 Blender 4.2+ 的新名字，否则引擎设置直接报错
        spec = _spec(engine="BLENDER_EEVEE", transparent=True)
        res = env.render(spec=spec)
        assert spec.engine == "BLENDER_EEVEE_NEXT"
        assert env.cmd == [
            str(env.exe), "--background", str(env.blend),
            "--python", str(env.out / "_render.py"), "--python-exit-code", "1",
        ]
        assert env.kwargs == {
            "capture_output": True, "text": True, "encoding": "utf-8",
            "errors": "replace", "timeout": 900}
        script = (env.out / "_render.py").read_text(encoding="utf-8")
        assert "engine = 'BLENDER_EEVEE_NEXT'" in script
        assert (env.out / "render.log").read_text(encoding="utf-8") == (
            "render ok\n--- stderr ---\n")
        assert res.frames_dir == env.out / "frames"
        assert len(list(res.frames_dir.glob("*.png"))) == 3
        assert res.duration == pytest.approx(3 / 24)
        assert res.data["frames"] == 3
        assert res.data["engine"] == "BLENDER_EEVEE_NEXT"
        assert res.data["log"] == str(env.out / "render.log")
        assert res.cost.amount_si == 0

    def test_render_new_engine_name_falls_back_to_old(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path,
                         supported=["BLENDER_EEVEE", "CYCLES"])
        spec = _spec(engine="BLENDER_EEVEE_NEXT")
        res = env.render(spec=spec)
        assert spec.engine == "BLENDER_EEVEE"
        assert res.data["engine"] == "BLENDER_EEVEE"

    def test_render_unsupported_engine_uses_first_supported(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path, supported=["CYCLES", "BLENDER_EEVEE"])
        spec = _spec(engine="FOO_ENGINE")
        res = env.render(spec=spec)
        assert spec.engine == "CYCLES"
        assert res.data["engine"] == "CYCLES"

    def test_render_without_exe(self, tmp_path, monkeypatch):
        monkeypatch.setattr(BlenderRenderer, "_exe", lambda self: "")
        with pytest.raises(ProviderError, match="Blender 未安装或 BLENDER_EXE 未配置"):
            BlenderRenderer({}).render(
                _scene(tmp_path), _camera(), _spec(), tmp_path / "out")

    def test_render_missing_scene(self, tmp_path, monkeypatch):
        monkeypatch.setattr(BlenderRenderer, "_exe", lambda self: "/fake/blender")
        scene = _scene(tmp_path, create=False)
        with pytest.raises(ProviderError) as ei:
            BlenderRenderer({}).render(scene, _camera(), _spec(), tmp_path / "out")
        assert "场景文件不存在" in str(ei.value)
        assert str(tmp_path / "scene.blend") in str(ei.value)
        # 场景不存在时不该建输出目录
        assert not (tmp_path / "out").exists()

    def test_render_timeout(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path)

        def boom(*a, **k):
            raise subprocess.TimeoutExpired(cmd=["blender"], timeout=900)

        monkeypatch.setattr(blender_mod.subprocess, "run", boom)
        with pytest.raises(ProviderError, match="Blender 渲染超时"):
            env.render()

    def test_render_oserror(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path)

        def boom(*a, **k):
            raise FileNotFoundError("blender.exe not found")

        monkeypatch.setattr(blender_mod.subprocess, "run", boom)
        with pytest.raises(ProviderError, match="调用 Blender 失败"):
            env.render()

    def test_render_nonzero_returncode_reports_tail(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path)
        env.write_frames = False
        env.result = SimpleNamespace(
            returncode=3, stdout="out text", stderr="E" * 600 + "TAIL")

        with pytest.raises(ProviderError) as ei:
            env.render()
        msg = str(ei.value)
        assert "Blender 返回 3" in msg
        # 只带最后 500 字，防止把整段超长日志塞进错误信息
        assert msg.endswith("TAIL")
        assert len(msg) < 600
        # 失败也要留下日志，方便用户排查
        assert (env.out / "render.log").exists()

    def test_render_no_png_output(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path)
        env.write_frames = False
        with pytest.raises(ProviderError, match="没有输出 PNG"):
            env.render()

    def test_render_invalid_first_frame(self, tmp_path, monkeypatch):
        env = _RenderEnv(monkeypatch, tmp_path)
        env.write_frames = False

        def fake_run(cmd, **kwargs):
            env.cmd = cmd
            env.kwargs = kwargs
            script = Path(cmd[cmd.index("--python") + 1])
            frames = script.parent / "frames"
            frames.mkdir(parents=True, exist_ok=True)
            # 有 .png 文件但不是真图片：必须校验失败，不能把坏帧交给合成
            (frames / "frame_0000.png").write_bytes(b"not a png" * 20)
            return env.result

        monkeypatch.setattr(blender_mod.subprocess, "run", fake_run)
        with pytest.raises(ProviderError, match="输出帧校验失败"):
            env.render()


# --------------------------------------------------------------------------- 脚本生成
class TestBuildScript:
    def _build(self, tmp_path, **kwargs):
        frames = tmp_path / "frames"
        spec = kwargs.pop("spec", _spec(
            width=1920, height=1080, fps=30, samples=64,
            engine="CYCLES", transparent=False))
        camera = kwargs.pop("camera", _camera(fps=30, duration=2.5))
        return BlenderRenderer({})._build_script(
            _scene(tmp_path), camera, spec, frames)

    def test_script_contains_render_settings(self, tmp_path):
        script = self._build(tmp_path)
        frames = tmp_path / "frames"
        assert "width, height = 1920, 1080" in script
        assert "fps = 30" in script
        assert "samples = 64" in script
        assert "engine = 'CYCLES'" in script
        assert "transparent = False" in script
        # 帧数按「相机时长 × 相机帧率」算，不是 RenderSpec 自己的 fps
        assert "frame_end = 75" in script
        assert "cam_name = 'MainCam'" in script
        assert "out_dir = " + repr(str(frames).replace("\\", "/")) in script
        assert "sc.render.resolution_x = width" in script
        assert 'sc.render.image_settings.file_format = "PNG"' in script
        assert 'sc.render.image_settings.color_mode = "RGBA"' in script
        assert "bpy.ops.render.render(animation=True)" in script
        # 清掉场景自带运镜 + 线性插值，避免相机飞走/先快后慢
        assert "cam.animation_data_clear()" in script
        assert "kp.interpolation = 'LINEAR'" in script

    def test_script_converts_camera_angles_to_radians(self, tmp_path):
        script = self._build(tmp_path)
        # 90° = 1.570796 弧度，不能把角度当弧度直接写进去
        assert "cam.rotation_euler = (1.570796, 0.000000, 0.000000)" in script
        assert "cam.location = (0.0000, -6.0000, 0.8000)" in script
        assert "cam.data.lens = 35.00" in script
        assert 'cam.keyframe_insert("location", frame=0)' in script
        assert 'cam.keyframe_insert("rotation_euler", frame=0)' in script
        assert 'cam.data.keyframe_insert("lens", frame=0)' in script
        assert 'cam.keyframe_insert("location", frame=75)' in script

    def test_empty_keyframes_still_produce_valid_script(self, tmp_path):
        cam = CameraPath(name="empty", fps=24, duration_sec=1.0)
        script = self._build(tmp_path, camera=cam)
        assert "frame_end = 24" in script
        assert "cam.keyframe_insert" not in script
        assert "bpy.ops.render.render(animation=True)" in script


# --------------------------------------------------------------------------- 占位渲染
class TestPlaceholder:
    def test_available_checks_pil(self, monkeypatch):
        assert Placeholder3D({}).available() is True
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "PIL" or name.startswith("PIL."):
                raise ImportError("blocked PIL")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        assert Placeholder3D({}).available() is False

    def test_render_writes_png_sequence(self, tmp_path):
        out = tmp_path / "out"
        cam = CameraPath(name="p", fps=10, duration_sec=0.2)
        spec = RenderSpec(width=16, height=16, fps=10, samples=1,
                          engine="BLENDER_EEVEE", transparent=True)
        # placeholder 不使用 scene，但接口要求传，给一个不存在的路径也不能报错
        scene = SceneAsset(name="s", blend_path=str(tmp_path / "none.blend"))
        res = Placeholder3D({}).render(scene, cam, spec, out)
        frames = sorted((out / "frames").glob("*.png"))
        assert len(frames) == 3
        assert res.frames_dir == out / "frames"
        assert res.duration == pytest.approx(0.2)
        assert res.data == {
            "frames": 3, "engine": "placeholder", "note": "占位渲染，未使用真实 3D"}
        assert res.cost.amount_si == 0
        with Image.open(frames[0]) as im:
            assert im.size == (16, 16)
