# -*- coding: utf-8 -*-
"""补测：manju.pipeline（项目、占位图、脚本/配音/画面/合成步骤、run_full/init_project）。

不调 LLM / TTS / ComfyUI / ffmpeg：全部 mock，文件只写 tmp_path。
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from manju import config, pipeline


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path, raising=False)
    return pipeline.Project("测试剧")


# --------------------------------------------------------------------------- Project / helpers
class TestProjectAndHelpers:
    def test_project_paths_and_script_io(self, project):
        assert project.name == "测试剧" and project.dir == Path(config.PROJECTS_DIR) / "测试剧"
        project.memory.save()
        assert (project.dir / "memory.json").exists()
        d = project.chapter_dir(1)
        assert d == project.dir / "chapter_001" and (d / "audio").is_dir() and (d / "images").is_dir()
        assert project.load_script(1) is None
        script = {"chapter": 1, "shots": [{"index": 1}]}
        p = project.save_script(1, script)
        assert p == d / "script.json" and project.load_script(1) == script
        assert json.loads(p.read_text(encoding="utf-8")) == script

    def test_shot_text(self):
        assert pipeline._shot_text({}) == ""
        assert pipeline._shot_text({"narration": " 旁白 "}) == "旁白"
        shot = {"narration": "开场", "dialogues": [
            {"role": "林越", "text": " 走 "}, {"role": "", "text": "无角色"}, {"role": "月白", "text": "  "},
            {"role": "月白"}]}
        assert pipeline._shot_text(shot) == "开场\n林越：走\n无角色"

    def test_placeholder_image(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "IMAGE_FINAL_W", 80, raising=False)
        monkeypatch.setattr(config, "IMAGE_FINAL_H", 60, raising=False)
        out = tmp_path / "nested" / "shot_01.png"
        p = pipeline._placeholder_image("任意文本", out)
        assert p == out and out.exists()
        im = Image.open(out)
        assert im.size == (80, 60) and im.mode == "RGB"
        # 自定义尺寸
        out2 = tmp_path / "small.png"
        pipeline._placeholder_image("x", out2, size=(32, 24))
        assert Image.open(out2).size == (32, 24)

    def test_pick_bgm(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "ASSETS_DIR", tmp_path, raising=False)
        assert pipeline._pick_bgm() is None                     # 没有 bgm 目录
        (tmp_path / "bgm").mkdir()
        assert pipeline._pick_bgm() is None                     # 空目录
        f1 = tmp_path / "bgm" / "a.mp3"
        f2 = tmp_path / "bgm" / "b.wav"
        f3 = tmp_path / "bgm" / "c.m4a"
        for i, f in enumerate((f1, f2, f3)):
            f.write_bytes(b"x")
        (tmp_path / "bgm" / "note.txt").write_text("x", encoding="utf-8")
        got = pipeline._pick_bgm()
        assert got in (f1, f2, f3)
        assert got.suffix in (".mp3", ".wav", ".m4a")

    def test_init_project(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(config, "PROJECTS_DIR", tmp_path, raising=False)
        p = pipeline.init_project("新剧", characters=[{"name": "A", "appearance": "黑发", "voice": "青年"},
                                                      {"name": "B"}], topic="故事正文")
        assert p.name == "新剧" and (p.dir / "input.txt").read_text(encoding="utf-8") == "故事正文"
        assert p.memory.get_character("A")["appearance_prompt"] == "黑发"
        assert p.memory.get_character("B")["appearance_prompt"] == ""
        assert "初始化" in capsys.readouterr().out
        # 已存在 input.txt 不被覆盖；不传 characters 也正常
        pipeline.init_project("新剧", topic="新正文")
        assert (p.dir / "input.txt").read_text(encoding="utf-8") == "故事正文"


# --------------------------------------------------------------------------- step_script
class TestStepScript:
    def test_script_flow(self, project, monkeypatch, capsys):
        project.memory.data["plot"]["foreshadowing"] = ["旧伏笔"]
        script = {"chapter": 2, "shots": [{"index": 1, "characters": ["A", "B"]}],
                  "character_updates": [{"name": "A", "appearance": "白衣", "state": "受伤"}, {"name": ""}],
                  "new_foreshadowing": ["新伏笔", "", None],
                  "summary": "本集摘要很长的内容" * 20}
        monkeypatch.setattr(pipeline.llm, "generate_script",
                            lambda text, memory, chapter=None, target_shots=None: (script, {"total_tokens": 123}))
        got = pipeline.step_script(project, "小说正文", chapter=2, shots=5)
        assert got is script
        assert project.load_script(2) == script
        assert "A" in project.memory.data["characters"] and "B" in project.memory.data["characters"]
        a = project.memory.get_character("A")
        assert a["appearance_prompt"] == "白衣" and a["state"] == "受伤"
        plot = project.memory.data["plot"]
        assert plot["chapter"] == 2 and plot["progress"] == (script["summary"] or "")[:120]
        assert plot["foreshadowing"] == ["旧伏笔", "新伏笔"]
        assert project.memory.data["rolling_summary"][-1].startswith("第2章：")
        out = capsys.readouterr().out
        assert "第 2 章" in out and "tokens: 123" in out

    def test_script_input_file_and_errors(self, project, monkeypatch):
        monkeypatch.setattr(pipeline.llm, "generate_script",
                            lambda text, memory, chapter=None, target_shots=None: ({"chapter": 1, "shots": []}, {}))
        with pytest.raises(pipeline.PipelineError) as ei:
            pipeline.step_script(project, None, chapter=1)
        assert "没有输入文本" in str(ei.value)
        (project.dir / "input.txt").write_text("来自文件", encoding="utf-8")
        seen = {}

        def fake(text, memory, chapter=None, target_shots=None):
            seen["text"] = text
            return {"chapter": 3, "shots": [{"characters": []}], "summary": ""}, {}

        monkeypatch.setattr(pipeline.llm, "generate_script", fake)
        pipeline.step_script(project, None, chapter=None, shots=7)
        assert seen["text"] == "来自文件"
        assert pipeline._shot_text is not None


# --------------------------------------------------------------------------- step_audio
class TestStepAudio:
    def _script(self):
        return {"chapter": 1, "shots": [
            {"index": 1, "characters": ["林越"], "sub_shots": []},
            {"index": 2, "characters": [], "sub_shots": []},
            {"index": 3, "characters": ["月白"], "sub_shots": [{"duration": 2.0, "text": "old"}]},
        ]}

    def test_no_script(self, project):
        with pytest.raises(pipeline.PipelineError) as ei:
            pipeline.step_audio(project, 1)
        assert "还没有脚本" in str(ei.value)

    def test_audio_flow(self, project, monkeypatch, capsys):
        script = self._script()
        monkeypatch.setattr(project, "load_script", lambda ch: script)
        monkeypatch.setattr(project, "save_script", lambda ch, s: None)
        lines_map = {1: [("林越", "台词一", "愤怒"), ("旁白", "旁白一", "")],
                     2: [],
                     3: [("", "无角色台词", "平静")]}
        monkeypatch.setattr(pipeline.shots, "shot_lines", lambda shot: lines_map[shot["index"]])
        voice_calls = []
        monkeypatch.setattr(pipeline.tts, "voice_for",
                            lambda role, memory, fallback_role=None: voice_calls.append((role, fallback_role)) or ("v_" + role))
        monkeypatch.setattr(pipeline.tts, "emotion_params", lambda emo: (1.1, 0.9))
        synth_calls = []

        def fake_synth(text, voice, out, rate=None, pitch=None):
            synth_calls.append((text, voice, Path(out).name, rate, pitch))
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_bytes(b"mp3")

        monkeypatch.setattr(pipeline.tts, "synthesize", fake_synth)
        # 第 1 镜两行分别返回 1.5 / 0（0 走兜底），第 3 镜第一行返回 2.0
        seq = iter([1.5, 0.0, 2.0])
        monkeypatch.setattr(pipeline.tts, "probe_duration", lambda p: p if False else next(seq))
        concat_calls = []

        def fake_concat(files, out):
            concat_calls.append(([Path(f).name for f in files], Path(out).name))
            return Path(out)

        monkeypatch.setattr(pipeline.tts, "concat_audio", fake_concat)
        monkeypatch.setattr(pipeline.shots, "build_sub_shots", lambda shot, total, line_durations=None: [
            {"duration": 1.5, "display": "字幕%d" % shot["index"]}])
        srt_calls = []
        monkeypatch.setattr(pipeline.tts, "build_srt",
                            lambda entries, out: srt_calls.append((entries, Path(out).name)) or Path(out))

        full, srt, cursor = pipeline.step_audio(project, 1)
        assert full == project.chapter_dir(1) / "audio" / "full.mp3"
        assert srt == project.chapter_dir(1) / "chapter_001.srt"
        # 第1镜两行 + 第3镜一行，共 3 句；第2镜无台词跳过
        assert [c[0] for c in synth_calls] == ["台词一", "旁白一", "无角色台词"]
        assert synth_calls[0][1] == "v_林越" and synth_calls[1][1] == "v_旁白"
        assert synth_calls[2][1] == "v_月白"          # 解析不出角色时用本镜默认角色
        assert all(c[3] == 1.1 and c[4] == 0.9 for c in synth_calls)
        shot1, shot2, shot3 = script["shots"]
        assert shot1["_duration"] == 1.5 + max(1.2, len("旁白一") / 5.5)   # fallback 时长
        assert shot1["_line_durs"][0] == 1.5 and "sub_shots" in shot1
        assert "_duration" not in shot2
        assert shot3["_duration"] == 2.0 and shot3["sub_shots"]
        entries, srt_name = srt_calls[0]
        assert srt_name == "chapter_001.srt" and len(entries) == 2      # 镜1 + 镜3 各一条字幕
        assert entries[0][0] == 0 and entries[0][2] == "字幕1" and entries[1][2] == "字幕3"
        assert cursor == 1.5 + 1.5
        assert concat_calls[-1][1] == "full.mp3"
        assert "合计" in capsys.readouterr().out


# --------------------------------------------------------------------------- step_images
class TestStepImages:
    def test_no_script_and_placeholder_mode(self, project, monkeypatch):
        monkeypatch.setattr(project, "load_script", lambda ch: None)
        with pytest.raises(pipeline.PipelineError) as ei:
            pipeline.step_images(project, 1)
        assert "没有脚本" in str(ei.value)

        script = {"chapter": 1, "shots": [{"index": 1, "image_prompt": "猫"}, {"index": 2, "narration": "旁白"},
                                          {"index": 3}]}
        monkeypatch.setattr(project, "load_script", lambda ch: script)
        made = []
        monkeypatch.setattr(pipeline, "_placeholder_image",
                            lambda prompt, out: (made.append((prompt, Path(out).name)), Path(out))[1])
        res = pipeline.step_images(project, 1, use_comfy=False)
        assert [p.name for p in res] == ["shot_01.png", "shot_02.png", "shot_03.png"]
        assert made[0] == ("猫", "shot_01.png") and made[1] == ("旁白", "shot_02.png") and made[2] == ("场景", "shot_03.png")

    def test_comfy_success_head_rule_and_fallback(self, project, monkeypatch, capsys):
        script = {"chapter": 1, "shots": [
            {"index": 1, "image_prompt": "p1", "characters": ["林越"], "shot_type": "中景"},
            {"index": 2, "image_prompt": "p2", "characters": ["林越"], "shot_type": "特写"},
            {"index": 3, "image_prompt": "p3", "characters": ["月白"], "shot_type": "空镜"},
            {"index": 4, "image_prompt": "p4", "characters": [], "shot_type": "中景"},
            {"index": 5, "image_prompt": "p5", "characters": ["新人"], "shot_type": "中景"},
        ]}
        monkeypatch.setattr(project, "load_script", lambda ch: script)
        monkeypatch.setattr(project, "save_script", lambda ch, s: None)
        monkeypatch.setattr(pipeline.image_gen, "is_alive", lambda: True)
        monkeypatch.setattr(pipeline.image_gen, "build_prompts", lambda shot, mem: ("pos", "neg"))
        calls, upscales = [], []
        fail_idx = {"shot_04.png"}

        def fake_generate(pos, negative_prompt=None, seed=None, out_path=None, use_ref=True, require_head=True):
            idx = Path(out_path).name
            calls.append((Path(out_path).name, seed, require_head))
            if idx in fail_idx:
                raise RuntimeError("comfy down")
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            Path(out_path).write_bytes(b"png")
            return str(out_path), seed, 1

        monkeypatch.setattr(pipeline.image_gen, "generate_one", fake_generate)
        monkeypatch.setattr(pipeline.image_gen, "upscale_hires", lambda p, o: upscales.append((p, o)))
        fallback = []
        monkeypatch.setattr(pipeline, "_placeholder_image", lambda prompt, out: fallback.append(Path(out).name) or Path(out))
        res = pipeline.step_images(project, 1, use_comfy=True)
        assert len(res) == 5
        by_name = {c[0]: c for c in calls}
        assert by_name["shot_01.png"][2] is True       # 中景+角色 → 需要头
        assert by_name["shot_02.png"][2] is False      # 特写不需要头
        assert by_name["shot_03.png"][2] is False      # 空镜不需要头
        assert by_name["shot_04.png"][2] is False      # 无角色
        assert by_name["shot_05.png"][2] is True
        # 林越 seed 来自 memory；shot_05 新人自动 ensure_character
        assert by_name["shot_01.png"][1] == project.memory.get_seed("林越")
        assert by_name["shot_05.png"][1] == project.memory.get_seed("新人")
        assert [Path(f).name for f in fallback] == ["shot_04.png"]     # 失败退回占位图
        assert len(upscales) == 4
        out = capsys.readouterr().out
        assert "ComfyUI 在线" in out and "退回占位图" in out


# --------------------------------------------------------------------------- step_render
class TestStepRender:
    def _prep(self, project, monkeypatch):
        script = {"chapter": 1, "shots": [
            {"index": 1, "sub_shots": [{"duration": 1.0}, {"duration": 2.0}], "_duration": 3.0},
            {"index": 2},
        ]}
        monkeypatch.setattr(project, "load_script", lambda ch: script)
        d = project.chapter_dir(1)
        (d / "images" / "shot_01.png").write_bytes(b"png")
        (d / "images" / "shot_02.png").write_bytes(b"png")
        return script, d

    def test_render_flow(self, project, monkeypatch):
        script, d = self._prep(project, monkeypatch)
        clip_calls = []
        monkeypatch.setattr(pipeline.video, "make_shot_clip",
                            lambda img, dur, clip, sub=None: (clip_calls.append((Path(img).name, dur, Path(clip).name)),
                                                               Path(clip).write_bytes(b"clip")))
        concat_calls = []
        monkeypatch.setattr(pipeline.video, "concat_clips",
                            lambda clips, out, fade=True: (concat_calls.append([Path(c).name for c in clips]),
                                                           Path(out).write_bytes(b"silent"), Path(out))[2])
        monkeypatch.setattr(pipeline.video, "apply_grade", lambda src, dst, strength=1.0: (Path(dst).write_bytes(b"graded"), Path(dst))[1])
        monkeypatch.setattr(pipeline.video, "build_bgm_plan", lambda shots, d: [])
        muxed = {}
        monkeypatch.setattr(pipeline.video, "mux_audio",
                            lambda silent, audio, out, bgm_path=None, bgm_volume=0.16: (muxed.update(
                                silent=Path(silent).name, audio=str(audio), out=Path(out).name, bgm=bgm_path),
                                Path(out).write_bytes(b"x" * 2048), Path(out))[2])
        monkeypatch.setattr(pipeline.tts, "probe_duration", lambda p: 4.2)
        monkeypatch.setattr(pipeline.video, "best_encoder", lambda: "h264")
        (d / "audio").mkdir(exist_ok=True)
        (d / "audio" / "full.mp3").write_bytes(b"a")
        out = pipeline.step_render(project, 1)
        assert out == d / "chapter_001.mp4" and out.exists()
        assert [c[1] for c in clip_calls] == [1.0, 2.0, 3.0]        # 镜1 两个子镜 + 镜2 兜底 3.0
        assert concat_calls and len(concat_calls[0]) == 3
        assert muxed["silent"] == "silent_graded.mp4" and muxed["bgm"] is None
        assert not list((d / "images").glob("_c*.mp4"))             # 临时 clips 已清

    def test_render_missing_script_and_images_and_srt_burn(self, project, monkeypatch):
        monkeypatch.setattr(project, "load_script", lambda ch: None)
        with pytest.raises(pipeline.PipelineError) as ei:
            pipeline.step_render(project, 1)
        assert "没有脚本" in str(ei.value)

        script, d = self._prep(project, monkeypatch)
        monkeypatch.setattr(project, "load_script", lambda ch: {"chapter": 1, "shots": [{"index": 1}]})
        for f in (d / "images").glob("*.png"):
            f.unlink()
        with pytest.raises(pipeline.PipelineError) as ei2:
            pipeline.step_render(project, 1)
        assert "还没有画面" in str(ei2.value)

        # SRT 存在 → drawtext 压制成功替换成片
        script, d = self._prep(project, monkeypatch)
        (d / "audio" / "full.mp3").write_bytes(b"a")
        (d / "chapter_001.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n", encoding="utf-8")
        monkeypatch.setattr(pipeline.video, "make_shot_clip", lambda img, dur, clip, sub=None: Path(clip).write_bytes(b"c") or Path(clip))
        monkeypatch.setattr(pipeline.video, "concat_clips", lambda clips, out, fade=True: (Path(out).write_bytes(b"s"), Path(out))[1])
        monkeypatch.setattr(pipeline.video, "apply_grade", lambda src, dst, strength=1.0: (_ for _ in ()).throw(RuntimeError("grade fail")))
        monkeypatch.setattr(pipeline.video, "build_bgm_plan", lambda shots, d: [])
        monkeypatch.setattr(pipeline.video, "mux_audio", lambda silent, audio, out, bgm_path=None, bgm_volume=0.16: (Path(out).write_bytes(b"o"), Path(out))[1])
        monkeypatch.setattr(pipeline.subtitles, "burn_with_drawtext",
                            lambda src, srt, final: Path(final).write_bytes(b"burned" * 300) or True)
        monkeypatch.setattr(pipeline.tts, "probe_duration", lambda p: 3.0)
        monkeypatch.setattr(pipeline.video, "best_encoder", lambda: "h264")
        out2 = pipeline.step_render(project, 1)
        assert out2.read_bytes().startswith(b"burned")

    def test_render_bgm_and_explicit_bgm(self, project, monkeypatch):
        script, d = self._prep(project, monkeypatch)
        (d / "audio").mkdir(exist_ok=True)
        (d / "audio" / "full.mp3").write_bytes(b"a")
        bgm = project.dir / "my.mp3"
        bgm.write_bytes(b"bgm")
        muxed = {}
        monkeypatch.setattr(pipeline.video, "make_shot_clip", lambda img, dur, clip, sub=None: (Path(clip).write_bytes(b"c"), Path(clip))[1])
        monkeypatch.setattr(pipeline.video, "concat_clips", lambda clips, out, fade=True: (Path(out).write_bytes(b"s"), Path(out))[1])
        monkeypatch.setattr(pipeline.video, "apply_grade", lambda src, dst, strength=1.0: (Path(dst).write_bytes(b"g"), Path(dst))[1])
        monkeypatch.setattr(pipeline.video, "mux_audio",
                            lambda silent, audio, out, bgm_path=None, bgm_volume=0.16: (muxed.update(bgm=bgm_path), Path(out).write_bytes(b"o"), Path(out))[2])
        monkeypatch.setattr(pipeline.tts, "probe_duration", lambda p: 3.0)
        monkeypatch.setattr(pipeline.video, "best_encoder", lambda: "h264")
        out = pipeline.step_render(project, 1, bgm=str(bgm))
        assert out.exists() and Path(muxed["bgm"]) == bgm


# --------------------------------------------------------------------------- run_full / mock
class TestRunFull:
    def test_success_and_mock_paths(self, monkeypatch, tmp_path):
        calls = []

        class FakeProject:
            def __init__(self, name):
                self.name = name
                self.dir = tmp_path / name
                self.memory = SimpleNamespace(data={"plot": {"chapter": 2}}, save=lambda: None)

            def chapter_dir(self, ch):
                d = self.dir / ("chapter_%03d" % int(ch))
                d.mkdir(parents=True, exist_ok=True)
                return d

        monkeypatch.setattr(pipeline, "Project", FakeProject)
        monkeypatch.setattr(pipeline, "step_script", lambda *a, **k: calls.append("script"))
        monkeypatch.setattr(pipeline, "step_audio", lambda p, ch: calls.append(("audio", ch)))
        monkeypatch.setattr(pipeline, "step_images", lambda p, ch, use_comfy=None: calls.append(("images", use_comfy)))
        monkeypatch.setattr(pipeline, "step_render", lambda p, ch: calls.append("render") or (p.dir / "out.mp4"))
        reviews = []
        monkeypatch.setattr(pipeline.notify, "review_card", lambda name, ch, mp4: reviews.append((name, ch, mp4)))
        mp4 = pipeline.run_full("剧", "正文", shots=3, use_comfy=False)
        assert mp4.name == "out.mp4" and calls == ["script", ("audio", 3), ("images", False), "render"]
        assert reviews and reviews[0][:2] == ("剧", 3)
        # mock 路径 + notify_review=False + 已有 chapter
        calls.clear()
        reviews.clear()
        import manju.cli as cli
        monkeypatch.setattr(cli, "mock_script", lambda p, ch: calls.append(("mock", ch)))
        pipeline.run_full("剧", mock=True, chapter=5, notify_review=False)
        assert calls == [("mock", 5), ("audio", 5), ("images", None), "render"] and not reviews

    def test_failure_writes_error_log_and_notifies(self, monkeypatch, tmp_path):
        class FakeProject:
            def __init__(self, name):
                self.dir = tmp_path / name
                self.memory = SimpleNamespace(data={"plot": {"chapter": 1}}, save=lambda: None)

            def chapter_dir(self, ch):
                d = self.dir / ("chapter_%03d" % int(ch))
                d.mkdir(parents=True, exist_ok=True)
                return d

        monkeypatch.setattr(pipeline, "Project", FakeProject)
        monkeypatch.setattr(pipeline, "step_script", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
        fails = []
        monkeypatch.setattr(pipeline.notify, "fail_card", lambda name, ch, msg: fails.append((name, ch, msg)))
        with pytest.raises(RuntimeError):
            pipeline.run_full("坏剧", "正文")
        err = tmp_path / "坏剧" / "chapter_002" / "error.log"
        assert err.exists() and "RuntimeError: boom" in err.read_text(encoding="utf-8")
        assert fails and fails[0][0] == "坏剧" and "boom" in fails[0][2]
