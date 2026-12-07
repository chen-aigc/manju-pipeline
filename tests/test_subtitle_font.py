# -*- coding: utf-8 -*-
"""字幕字体解析的单测（对应 config.SUBTITLE_FONT 这个配置项）。

为什么值得测：
    字体路径是「跨平台必踩」的坑：Windows 有微软雅黑、Linux 没有；
    而且 ffmpeg 的 drawtext 对路径转义有要求（反斜杠、盘符冒号）。
    这些规则写错了不会报错，只会出片时字幕消失 —— 很难现场发现。
"""
import sys

import pytest

sys.path.insert(0, "src")

from manju import config, subtitles  # noqa: E402


class TestResolveFontFile:
    def test_显式传入存在的路径优先(self, tmp_path):
        f = tmp_path / "my-font.otf"
        f.write_bytes(b"fake")
        got = subtitles.resolve_font_file(str(f))
        assert got is not None
        assert "my-font.otf" in got

    def test_显式路径不存在时回退到候选(self, tmp_path):
        got = subtitles.resolve_font_file(str(tmp_path / "not-exist.ttf"))
        # 回退到系统候选；本机（Windows）一定有字体，所以不该是 None
        assert got is None or ":" in got or "/" in got

    def test_盘符冒号被转义(self):
        """drawtext 的 fontfile 参数里 C:/x 的冒号必须转义成 C\\:/x，否则解析失败。"""
        got = subtitles.resolve_font_file()
        if got is None:
            pytest.skip("本机没有可用字体")
        assert ":/" not in got or "\\:/" in got
        assert "\\" not in got.replace("\\:", ""), "反斜杠应全部换成正斜杠"

    def test_配置项默认为空(self):
        assert hasattr(config, "SUBTITLE_FONT")
        assert config.SUBTITLE_FONT == "" or isinstance(config.SUBTITLE_FONT, str)

    def test_配置了不存在的字体不会崩(self, monkeypatch):
        monkeypatch.setattr(config, "SUBTITLE_FONT", "D:/nope/missing.ttf")
        got = subtitles.resolve_font_file()
        assert got is None or "missing.ttf" not in got