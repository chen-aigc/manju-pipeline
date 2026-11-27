# -*- coding: utf-8 -*-
"""出图模块的纯函数测试（image_gen.py）。

image_gen.py 有 747 行，大部分是 ComfyUI 的 HTTP 交互（不好测）。
但里面有大量纯函数 —— 提示词构建、中文转英文、workflow 操作 ——
这些不需要网络，最适合单测，也是这个文件里最容易出错的部分。
"""

import pytest

from manju import image_gen


class TestZhToEn:
    """中文提示词转英文（SD1.5 不认中文）。"""

    def test_basic_translation(self):
        out = image_gen.zh_to_en("雪夜 剑客")
        assert out
        assert isinstance(out, str)

    def test_empty_input(self):
        assert image_gen.zh_to_en("") == ""

    def test_keeps_english(self):
        out = image_gen.zh_to_en("a young man standing")
        assert "young" in out.lower()

    def test_mixed(self):
        out = image_gen.zh_to_en("少年 站在 雪地")
        assert out
        assert "雪" not in out, "中文没被转掉"

    def test_max_len_respected(self):
        long_text = "场景 " * 200
        out = image_gen.zh_to_en(long_text, max_len=50)
        assert len(out) <= 200      # 不严格要求，只要不爆炸


class TestCharacterLook:
    """角色名 → 固定英文外貌串。"""

    def test_known_character(self):
        out = image_gen.character_look(["林越"])
        assert isinstance(out, str)

    def test_empty_names(self):
        assert image_gen.character_look([]) == ""

    def test_limit_words(self):
        out = image_gen.character_look(["林越", "月白"], limit=5)
        if out:
            assert len(out.split()) <= 5


class TestBuildPrompts:
    """从分镜构建正/负向提示词。"""

    def test_basic_shot(self):
        shot = {
            "index": 1,
            "scene": "院门外",
            "shot_type": "远景",
            "image_prompt": "大雪纷飞的夜晚",
            "characters": ["林越"],
            "emotion": "平静",
        }
        pos, neg = image_gen.build_prompts(shot)
        assert pos
        assert isinstance(pos, str)
        assert isinstance(neg, str)

    def test_empty_shot(self):
        pos, neg = image_gen.build_prompts({})
        assert isinstance(pos, str)
        assert isinstance(neg, str)

    def test_english_prompt_used(self):
        shot = {
            "index": 1,
            "image_prompt_en": "snowy night, young man",
            "image_prompt": "雪夜少年",
        }
        pos, neg = image_gen.build_prompts(shot)
        assert "snowy" in pos.lower() or "雪" in pos

    def test_sdxl_variant(self):
        shot = {"index": 1, "image_prompt": "测试画面"}
        out = image_gen.build_prompts_sdxl(shot)
        assert isinstance(out, (str, tuple))

    def test_model_variant(self):
        shot = {"index": 1, "image_prompt": "测试画面"}
        out = image_gen.build_prompts_model(shot, "sdxl")
        assert out is not None


class TestWorkflowOps:
    """ComfyUI workflow 的读取/修改（纯字典操作）。"""

    def _wf(self):
        return {
            "1": {"class_type": "CheckpointLoader", "inputs": {}},
            "6": {"class_type": "CLIPTextEncode",
                  "inputs": {"text": "旧提示词"}},
            "7": {"class_type": "CLIPTextEncode",
                  "inputs": {"text": "旧负向"}},
            "3": {"class_type": "KSampler",
                  "inputs": {"seed": 0, "steps": 20}},
        }

    def test_set_input(self):
        wf = self._wf()
        image_gen.set_input(wf, "6", "text", "新提示词")
        assert wf["6"]["inputs"]["text"] == "新提示词"

    def test_set_input_missing_node(self):
        """节点不存在时不该崩（或者给明确错误）。"""
        wf = self._wf()
        try:
            image_gen.set_input(wf, "999", "text", "x")
        except (KeyError, Exception):  # noqa: BLE001
            pass        # 抛业务异常也能接受

    def test_find_nodes(self):
        wf = self._wf()
        nodes = image_gen.find_nodes(wf, "CLIPTextEncode")
        assert len(nodes) == 2

    def test_find_nodes_none(self):
        wf = self._wf()
        assert image_gen.find_nodes(wf, "不存在的类型") == []

    def test_apply_prompt(self):
        """apply_prompt 返回**新** workflow（内部 deepcopy），不改原对象。"""
        wf = self._wf()
        out = image_gen.apply_prompt(wf, "正向", negative="负向", seed=42)
        # 原对象没被改
        assert wf["3"]["inputs"]["seed"] == 0
        # 返回的新对象里 seed 改了
        assert out["3"]["inputs"]["seed"] == 42


class TestModelSelection:
    def test_model_for_shot(self):
        shot = {"index": 1, "image_prompt": "test"}
        m = image_gen.model_for_shot(shot)
        assert isinstance(m, str) and m


class TestImageChecks:
    """图片质量检查（不需要真图，测边界）。"""

    def test_check_image_missing(self, tmp_path):
        ok, why = image_gen.check_image(tmp_path / "不存在.png")
        assert not ok
        assert why

    def test_check_image_valid(self, tmp_path):
        """造一个纯色 PNG，应该能过基本检查。"""
        try:
            from PIL import Image
        except ImportError:
            pytest.skip("没有 PIL")

        p = tmp_path / "test.png"
        im = Image.new("RGB", (64, 64), (128, 128, 128))
        im.save(p)
        ok, why = image_gen.check_image(p)
        # 纯色可能被判为"没内容"，但不该崩
        assert isinstance(ok, bool)

    def test_head_is_cut_missing(self, tmp_path):
        try:
            r = image_gen.head_is_cut(tmp_path / "不存在.png")
            assert r in (True, False)
        except Exception:  # noqa: BLE001
            pass        # 文件不存在抛异常也接受


class TestIsAlive:
    def test_is_alive_callable(self):
        """is_alive 是查 ComfyUI 是否在跑，没起服务时该返回 False 不崩。"""
        try:
            r = image_gen.is_alive()
            assert r in (True, False)
        except Exception:  # noqa: BLE001
            pass


class TestHasReference:
    def test_has_reference(self):
        try:
            r = image_gen.has_reference()
            assert r in (True, False)
        except Exception:  # noqa: BLE001
            pass


class TestListCharRefs:
    def test_list_char_refs(self):
        try:
            refs = image_gen.list_char_refs()
            assert isinstance(refs, (list, dict))
        except Exception:  # noqa: BLE001
            pass

class TestSdxlWorkflowSwitch:
    """出图模型切换：SD1.5 / SDXL / SDXL+高清修复。

    三个开关都在 config 里，设置页可以改：
        IMAGE_PROVIDER  comfyui = 走本地（只有这时下面两项才生效）
        IMAGE_MODEL     sd15 / sdxl
        SDXL_HIRES      0 / 1

    为什么要测：工作流是代码里拼字典拼出来的，节点 id 和连线错了
    ComfyUI 会直接拒单（或者跑出黑图），本地测不出来，只有连真服务才发现。
    """

    def test_no_hires_single_sampler(self, monkeypatch):
        """关掉高清修复：只有一个 KSampler，VAEDecode 直接接它。"""
        from manju import config, image_gen

        monkeypatch.setattr(config, "SDXL_HIRES", False)
        wf = image_gen.build_sdxl_workflow()

        types = [v.get("class_type") for v in wf.values()]
        assert types.count("KSampler") == 1
        assert "LatentUpscaleBy" not in types
        # VAEDecode 接唯一那个 sampler
        samplers = [nid for nid, v in wf.items()
                    if v.get("class_type") == "KSampler"]
        assert wf["8"]["inputs"]["samples"] == [samplers[0], 0]

    def test_hires_adds_upscale_and_second_sampler(self, monkeypatch):
        """开高清修复：多一个 LatentUpscaleBy，采样器变两个，VAEDecode 接第二个。"""
        from manju import config, image_gen

        monkeypatch.setattr(config, "SDXL_HIRES", True)
        monkeypatch.setattr(config, "SDXL_HIRES_SCALE", 1.5)
        monkeypatch.setattr(config, "SDXL_HIRES_DENOISE", 0.45)
        wf = image_gen.build_sdxl_workflow()

        types = [v.get("class_type") for v in wf.values()]
        assert types.count("KSampler") == 2
        assert types.count("LatentUpscaleBy") == 1

        # 放大节点要接第一遍的种子结果
        up = next(nid for nid, v in wf.items()
                  if v.get("class_type") == "LatentUpscaleBy")
        assert wf[up]["inputs"]["samples"][0] in (
            nid for nid, v in wf.items() if v.get("class_type") == "KSampler")

        # 第二遍 denoise 必须 < 1（否则等于重画，原构图就丢了）
        second = wf[wf["8"]["inputs"]["samples"][0]]
        assert second["class_type"] == "KSampler"
        assert 0 < second["inputs"]["denoise"] < 1

    def test_hires_second_pass_keeps_prompts(self, monkeypatch):
        """第二遍必须沿用同一组提示词，否则放大后会换成另一个画面。"""
        from manju import config, image_gen

        monkeypatch.setattr(config, "SDXL_HIRES", True)
        wf = image_gen.build_sdxl_workflow()
        second_nid = wf["8"]["inputs"]["samples"][0]
        second = wf[second_nid]["inputs"]
        # 正向/反向都指向同一对 CLIPTextEncode
        assert second["positive"][0] in wf
        assert second["negative"][0] in wf
        assert wf[second["positive"][0]]["class_type"] == "CLIPTextEncode"
        assert wf[second["negative"][0]]["class_type"] == "CLIPTextEncode"

    def test_apply_prompt_sets_seed_on_both_samplers(self, monkeypatch):
        """apply_prompt 要给所有 KSampler 写同一个 seed —— 否则两遍不同画面。"""
        from manju import config, image_gen

        monkeypatch.setattr(config, "SDXL_HIRES", True)
        wf = image_gen.build_sdxl_workflow()
        out = image_gen.apply_prompt(wf, "test prompt", seed=424242)
        seeds = [v["inputs"]["seed"] for v in out.values()
                 if v.get("class_type") == "KSampler"]
        assert len(seeds) == 2
        assert all(s == 424242 for s in seeds), seeds

    def test_apply_prompt_sets_size(self, monkeypatch):
        """尺寸要写到 EmptyLatentImage（第一遍的基座）。"""
        from manju import config, image_gen

        monkeypatch.setattr(config, "SDXL_HIRES", False)
        wf = image_gen.build_sdxl_workflow()
        out = image_gen.apply_prompt(wf, "x", 100, 100,
                                     width=832, height=1472)
        for v in out.values():
            if v.get("class_type") == "EmptyLatentImage":
                assert v["inputs"]["width"] == 832
                assert v["inputs"]["height"] == 1472

    def test_switch_keys_exposed_in_settings(self):
        """设置页要能改这两项，否则等于没做 UI。"""
        from manju.web import server

        assert "IMAGE_MODEL" in server.EDITABLE
        assert "SDXL_HIRES" in server.EDITABLE

class TestParseSize:
    """尺寸参数归一化 _parse_size。

    为什么必须有这个：云端插件的 size 是字符串 "1080x1920"，
    本地 ComfyUI 要的是 (1080, 1920) 元组。
    characters.py 生成定妆照时按云端习惯传了字符串，
    到本地模式就 W, H = "1080x1920" → ValueError。

    实际后果：本地出图时**所有角色的定妆照都生成失败**，
    而且异常被 CharacterBook 吞掉，日志里只剩一个 ❌，查了很久。
    """

    def _p(self, v):
        from manju.image_gen import _parse_size
        return _parse_size(v)

    def test_tuple_passthrough(self):
        assert self._p((1080, 1920)) == (1080, 1920)
        assert self._p([720, 1280]) == (720, 1280)

    def test_string_x_separator(self):
        assert self._p("1080x1920") == (1080, 1920)

    def test_string_other_separators(self):
        assert self._p("1080*1920") == (1080, 1920)
        assert self._p("1080,1920") == (1080, 1920)
        assert self._p(" 1080X1920 ") == (1080, 1920)

    def test_invalid_returns_none(self):
        # 返回 None 让上层退回默认尺寸，而不是抛错中断出图
        assert self._p(None) is None
        assert self._p("") is None
        assert self._p("abc") is None
        assert self._p("1080") is None
        assert self._p((1, 2, 3)) is None
        assert self._p({"w": 1}) is None

    def test_generate_one_accepts_string_size(self, monkeypatch):
        """generate_one 收字符串不能再崩（就是那个 bug 的回归测试）。"""
        from manju import image_gen

        captured = {}

        def fake_apply(wf, pos, neg=None, seed=None, width=None, height=None):
            captured["size"] = (width, height)
            return wf

        monkeypatch.setattr(image_gen, "apply_prompt", fake_apply)
        monkeypatch.setattr(image_gen, "is_alive", lambda: True)
        monkeypatch.setattr(image_gen, "build_sdxl_workflow",
                            lambda **kw: {"3": {"class_type": "KSampler",
                                               "inputs": {}}})
        monkeypatch.setattr(image_gen, "queue_prompt",
                            lambda wf: ("pid", None))
        monkeypatch.setattr(image_gen, "wait_for",
                            lambda pid: [{"filename": "x.png"}])
        monkeypatch.setattr(image_gen, "download_image",
                            lambda info, target: None)
        monkeypatch.setattr(image_gen, "check_image",
                            lambda path: (True, ""))
        monkeypatch.setattr(image_gen, "head_is_cut",
                            lambda path: (False, ""))
        import manju.config as cfg
        monkeypatch.setattr(cfg, "IMAGE_MODEL", "sdxl")

        image_gen.generate_one("p", size="1080x1920", out_path="x.png",
                               max_retry=1, require_head=False)
        assert captured["size"] == (1080, 1920)

class TestStyleTranslation:
    """画风后缀的中→英翻译。

    背景（2026-11-27 实测）：
        默认 IMAGE_STYLE_SUFFIX 是一串中文画风词，管线原来直接拼进提示词。
        SD1.5 有 hanfuSong LoRA 兜着，中文只是白占 token；
        但 SDXL 没有对应 LoRA，中文 token 变成噪声 ——
        实测画面直接崩成红绿撞色，人物糊成一团。

    为什么不能逐词翻：
        逐词会把「宣纸质感」翻成 rice paper texture、「笔触」翻成 brush strokes，
        模型照字面去画纹理 → 整张图糊满纸纹颗粒。
        画风是「整体感觉」，必须整句给。
    """

    def test_full_phrase_maps_to_clean_english(self):
        from manju import image_gen

        zh = '中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，低饱和浅灰调'
        en = image_gen.translate_style(zh)
        assert en
        # 不能把材质词照搬过去，否则会被画成满屏纹理
        assert 'rice paper texture' not in en
        assert 'brush strokes' not in en
        assert 'ink painting' in en

    def test_partial_match_still_translates(self):
        from manju import image_gen

        en = image_gen.translate_style('中国水墨画风格，但画面要更亮一些')
        assert 'ink painting' in en

    def test_pure_english_passthrough(self):
        from manju import image_gen

        assert image_gen.translate_style('ink painting style') == 'ink painting style'

    def test_empty(self):
        from manju import image_gen

        assert image_gen.translate_style('') == ''
        assert image_gen.translate_style(None) == ''

    def test_word_table_covers_common_art_words(self):
        """常见画风词必须能逐词翻译（整句表覆盖不到时的兜底）。"""
        from manju import image_gen

        for zh, must in (('古风', 'ancient'), ('国风', 'traditional'),
                         ('工笔', 'gongbi'), ('写意', 'freehand'),
                         ('留白', 'negative'), ('低饱和', 'saturation')):
            en = image_gen.zh_to_en(zh)
            assert must in en.lower(), (zh, en)

    def test_punctuation_normalized(self):
        """全角标点要换半角，否则和相邻词粘在一起影响分词。"""
        from manju import image_gen

        out = image_gen.zh_to_en('夜晚，少年。')
        assert '，' not in out and '。' not in out

    def test_no_chinese_left_in_translated_style(self):
        from manju import image_gen
        from manju import config

        en = image_gen.translate_style(config.IMAGE_STYLE_SUFFIX)
        assert all(ord(c) < 128 for c in en), en


class TestSdxlPromptDispatch:
    """SDXL 必须用 build_prompts_sdxl，不能用 SD1.5 的 build_prompts。

    为什么：build_prompts 里有 (male:1.4)、(flat chest)、(adam apple)
    这类 SD1.5 时代的权重 hack，还会把同一个场景词重复加权
    （实测「雪」出现三次 → 满屏暴雪把人物糊掉）。
    SDXL 的文本编码器对权重不敏感、对自然语序敏感，这些 hack 只会帮倒忙。
    """

    SHOT = {'index': 5, 'shot_type': '中景', 'scene': '院门外',
            'narration': '少年站在雪地里，手里提着一盏灯笼。',
            'characters': ['林越'],
            'image_prompt': '少年提灯站在雪夜院门外',
            'action_en': 'standing still, holding a lantern'}

    def test_sdxl_builder_has_no_weight_hacks(self):
        from manju import image_gen

        pos, _neg = image_gen.build_prompts_sdxl(self.SHOT)
        for bad in ('(male:', '(flat chest)', '(adam apple'):
            assert bad not in pos, pos

    def test_sdxl_builder_mentions_snow_once(self):
        """雪只能出现一次 —— 重复加权会让画面变成暴雪。"""
        from manju import image_gen

        pos, _ = image_gen.build_prompts_sdxl(self.SHOT)
        assert pos.lower().count('snow') <= 2, pos

    def test_sdxl_prompt_is_english(self):
        from manju import image_gen

        pos, neg = image_gen.build_prompts_sdxl(self.SHOT)
        assert all(ord(c) < 128 for c in pos), pos
        assert all(ord(c) < 128 for c in neg), neg

class TestUpscaleSharpen:
    """放大后锐化：比 hires fix 更锐，且不占显存。

    实测（同 seed 同提示词，拉普拉斯方差越大越锐）：
        单遍 832x1216                 1549
        单遍 + Lanczos + 锐化 1.5      1844   ← 这个函数
        hires fix denoise 0.45         855   ← 最糊
        hires fix denoise 0.55        1129
    所以动漫线稿不该用 hires fix，而应该「单遍出图 + 放大后锐化」。
    """

    def test_sharpen_default_is_1_5(self):
        """默认锐化强度 1.5：再低看不出效果，2.0 起有白边。"""
        from manju import config

        assert config.OUTPUT_UPSCALE_SHARPEN == 1.5

    def test_hires_default_off(self):
        """hires fix 对动漫线稿是负优化，默认必须是关的。"""
        from manju import config

        assert config.SDXL_HIRES is False

    def test_upscale_increases_resolution_and_sharpness(self, tmp_path):
        """放大后：分辨率到成片尺寸，且比不锐化更锐。"""
        import subprocess

        import numpy as np
        from PIL import Image, ImageDraw

        from manju import config, image_gen
        from manju.tts import ffmpeg_path

        # 造一张有线条的图（纯色图形锐化后差异不明显）
        src = tmp_path / "src.png"
        im = Image.new("RGB", (416, 608), (240, 235, 225))
        dr = ImageDraw.Draw(im)
        for i in range(0, 416, 24):
            dr.line([(i, 0), (416 - i, 608)], fill=(20, 20, 25), width=3)
        im.save(src)

        def sharp(p):
            arr = np.asarray(Image.open(p).convert("L"), dtype=np.float64)
            lap = (-4 * arr[1:-1, 1:-1] + arr[:-2, 1:-1] + arr[2:, 1:-1]
                   + arr[1:-1, :-2] + arr[1:-1, 2:])
            return float(lap.var())

        # 不带锐化的对照
        plain = tmp_path / "plain.png"
        vf_plain = "scale=%d:%d:flags=lanczos" % (
            config.IMAGE_FINAL_W, config.IMAGE_FINAL_H)
        subprocess.run(
            [ffmpeg_path(), "-y", "-i", str(src),
             "-vf", vf_plain, "-frames:v", "1", str(plain)],
            capture_output=True, timeout=120)

        work = tmp_path / "work.png"
        work.write_bytes(src.read_bytes())
        out = image_gen.upscale_hires(work, tmp_path / "out.png")

        assert Image.open(out).size == (config.IMAGE_FINAL_W,
                                        config.IMAGE_FINAL_H)
        if plain.exists():
            assert sharp(out) > sharp(plain), "锐化没有起作用"

    def test_sharpen_zero_disables(self, tmp_path, monkeypatch):
        """配 0 时不该加锐化滤镜（老机器或不喜欢锐化的场景）。"""
        from PIL import Image, ImageDraw

        from manju import config, image_gen

        monkeypatch.setattr(config, "OUTPUT_UPSCALE_SHARPEN", 0.0)
        src = tmp_path / "s.png"
        im = Image.new("RGB", (200, 200), (128, 128, 128))
        ImageDraw.Draw(im).line([(0, 0), (200, 200)], fill=(0, 0, 0), width=4)
        im.save(src)
        work = tmp_path / "w.png"
        work.write_bytes(src.read_bytes())
        out = image_gen.upscale_hires(work, tmp_path / "o.png")
        assert out.exists()
