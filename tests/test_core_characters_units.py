# -*- coding: utf-8 -*-
"""角色定妆照库（core/characters.py）单元测试。

图像插件用假对象（写一个 >1KB 的假文件），全部落盘在 tmp_path。
"""
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from manju.core import characters
from manju.core.characters import CharacterBook


class _FakeIP:
    def __init__(self, tmp_path, *, size=2048, raises=None, missing=False, retries=0):
        self.calls = []
        self.size = size
        self.raises = raises
        self.missing = missing
        self.retries = retries
        self.src = tmp_path / "_gen_src.png"

    def generate(self, prompt, ref="", seed=0, size="1024x1024"):
        self.calls.append({"prompt": prompt, "ref": ref, "seed": seed, "size": size})
        if self.raises:
            raise self.raises
        if self.missing:
            return SimpleNamespace(path=self.src)
        # 用内建 open 写源图，避免测试里 patch Path.write_bytes 时误伤
        with open(self.src, "wb") as fh:
            fh.write(b"x" * self.size)
        return SimpleNamespace(path=self.src)


@pytest.fixture
def book(tmp_path):
    return CharacterBook(tmp_path / "chapter_001")


class TestBasics:
    def test_init_creates_dir_and_style(self, tmp_path):
        b = CharacterBook(tmp_path / "ch", image_provider=None, style_suffix="  电影感  ")
        assert b.dir == tmp_path / "ch" / "characters" and b.dir.is_dir()
        assert b.style == "电影感" and b.ip is None
        assert b.cache == {} and b.failed == {}
        b2 = CharacterBook(tmp_path / "ch2", style_suffix=None)
        assert b2.style == ""

    def test_safe_names(self):
        assert CharacterBook._safe("林越") == "林越"
        assert CharacterBook._safe("a/b:c*?<>|\"") == "a_b_c______"
        assert len(CharacterBook._safe("x" * 100)) == 40
        assert CharacterBook._safe(None) == "None"

    def test_desc_of(self):
        obj = {"age": "18岁", "gender": "男", "hair": "黑发", "face": "", "outfit": "青衫",
               "weapon": None, "desc": "眼神倔强", "other": "忽略"}
        assert characters._desc_of(obj) == "18岁，男，黑发，青衫，眼神倔强"
        assert characters._desc_of({}) == ""
        # description 作为兜底字段也支持
        assert characters._desc_of({"description": "白发老者"}) == "白发老者"

    def test_collect_roles(self):
        script = {
            "shots": [
                {"characters": ["林越", {"name": "月白", "outfit": "白衣", "hair": "长发"}, "  ", "", {"name": ""}, None]},
                {"characters": [{"name": "林越", "outfit": "旧衣服"}, "老者"]},
            ],
            "character_profiles": {
                "林越": {"outfit": "新衣服", "desc": "主角"},
                "月白": "覆盖描述",
                "  ": "空名字忽略",
                "新角色": "只有描述",
            },
        }
        roles = CharacterBook._collect_roles(script)
        assert list(roles)[:2] == ["林越", "月白"]
        assert roles["林越"] == "新衣服，主角"          # 顶层档案覆盖 shots 里的
        assert roles["月白"] == "覆盖描述"
        assert roles["老者"] == ""
        assert roles["新角色"] == "只有描述"
        assert "空名字忽略" not in roles.values() and "空名字忽略" not in roles

    def test_collect_roles_roles_alias_and_bad_shapes(self):
        script = {"shots": [{"characters": []}, {"characters": None}, {}],
                  "roles": {"甲": "描述甲"}}
        assert CharacterBook._collect_roles(script) == {"甲": "描述甲"}
        assert CharacterBook._collect_roles({"roles": ["x"]}) == {}
        assert CharacterBook._collect_roles({}) == {}


class TestGetHas:
    def test_empty_and_missing(self, book, tmp_path):
        assert book.get("") is None and book.get(None) is None and book.get("  ") is None
        assert book.get("林越") is None and book.has("林越") is False

    def test_size_threshold_and_extensions(self, book):
        small = book.dir / "小图.png"
        small.write_bytes(b"x" * 100)
        assert book.get("小图") is None and book.has("小图") is False
        for ext, name in ((".png", "甲"), (".jpg", "乙"), (".jpeg", "丙")):
            (book.dir / (name + ext)).write_bytes(b"x" * 2048)
            p = book.get(name)
            assert p == book.dir / (name + ext) and book.has(name) is True
        # 缓存：二次调用直接命中 cache
        p = book.get("甲")
        assert "甲" in book.cache and book.cache["甲"] == p
        # 同名的 png 优先于 jpg（按 .png/.jpg/.jpeg 顺序）
        (book.dir / "丁.png").write_bytes(b"y" * 2048)
        (book.dir / "丁.jpg").write_bytes(b"y" * 2048)
        assert book.get("丁").name == "丁.png"

    def test_get_uses_safe_name(self, book):
        (book.dir / "a_b.png").write_bytes(b"x" * 2048)
        assert book.get("a/b") == book.dir / "a_b.png"


class TestEnsure:
    def test_empty_name_returns_none(self, book):
        assert book.ensure("") is None and book.ensure(None) is None
        assert book.failed == {}

    def test_existing_skips_generate(self, book, tmp_path):
        existing = book.dir / "林越.png"
        existing.write_bytes(b"x" * 2048)
        ip = _FakeIP(tmp_path)
        book.ip = ip
        assert book.ensure("林越") == existing
        assert ip.calls == []

    def test_no_provider_marks_failed(self, book):
        assert book.ensure("林越") is None
        assert book.failed == {"林越": "没有图像插件"}
        # 失败后本次不再重试
        assert book.ensure("林越") is None and book.failed["林越"] == "没有图像插件"

    def test_failed_remembered_without_retry(self, book, tmp_path):
        ip = _FakeIP(tmp_path, raises=RuntimeError("接口 500"))
        book.ip = ip
        assert book.ensure("林越", "黑发少年") is None
        assert book.failed["林越"] == "接口 500"
        assert book.ensure("林越", "黑发少年") is None
        assert len(ip.calls) == 1

    def test_success_prompt_and_file(self, book, tmp_path):
        ip = _FakeIP(tmp_path)
        book.ip = ip
        book.style = "电影感"
        dst = book.ensure("林越", "黑发少年", "服装统一")
        assert dst == book.dir / "林越.png" and dst.exists()
        assert dst.stat().st_size == 2048 and book.cache["林越"] == dst
        assert len(ip.calls) == 1
        call = ip.calls[0]
        assert call["ref"] == "" and call["seed"] == -1 and call["size"] == "1080x1920"
        prompt = call["prompt"]
        for part in ("林越", "黑发少年", "服装统一", "同一部作品的角色设定图",
                     characters.REF_PROMPT_TAIL.lstrip("，"), "电影感"):
            assert part in prompt
        # 没有 description/extra 时的最小 prompt
        ip2 = _FakeIP(tmp_path)
        book2 = CharacterBook(tmp_path / "ch2", image_provider=ip2)
        d2 = book2.ensure("月白")
        assert d2 == tmp_path / "ch2" / "characters" / "月白.png"
        assert ip2.calls[0]["prompt"].startswith("月白，同一部作品的角色设定图")
        assert ip2.calls[0]["prompt"].endswith(characters.REF_PROMPT_TAIL)

    def test_style_not_duplicated(self, book, tmp_path):
        ip = _FakeIP(tmp_path)
        book.ip = ip
        book.style = "古风"
        book.ensure("甲", "古风少年")
        assert ip.calls[0]["prompt"].count("古风") == 1

    def test_invalid_generated_files(self, book, tmp_path):
        ip = _FakeIP(tmp_path, missing=True)
        book.ip = ip
        assert book.ensure("甲", "描述") is None
        assert book.failed["甲"] == "生成的图无效"
        ip2 = _FakeIP(tmp_path, size=10)
        book2 = CharacterBook(tmp_path / "ch2", image_provider=ip2)
        assert book2.ensure("乙") is None and book2.failed["乙"] == "生成的图无效"

    def test_copy_retry_then_success(self, book, tmp_path, monkeypatch):
        ip = _FakeIP(tmp_path)
        book.ip = ip
        sleeps = []
        monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))
        real_write = Path.write_bytes
        attempts = {"n": 0}

        def flaky_write(self, data):
            attempts["n"] += 1
            if attempts["n"] <= 2:
                raise PermissionError("文件被占用")
            return real_write(self, data)

        monkeypatch.setattr(Path, "write_bytes", flaky_write)
        dst = book.ensure("甲")
        assert dst is not None and attempts["n"] == 3
        assert sleeps == [0.5, 0.5]

    def test_copy_failure_after_retries(self, book, tmp_path, monkeypatch):
        ip = _FakeIP(tmp_path)
        book.ip = ip
        monkeypatch.setattr(time, "sleep", lambda s: None)
        monkeypatch.setattr(Path, "write_bytes",
                            lambda self, data: (_ for _ in ()).throw(PermissionError("锁死")))
        assert book.ensure("甲") is None
        assert book.failed["甲"] == "拷贝定妆照失败（文件被占用）"

    def test_generate_exception_truncated(self, book, tmp_path):
        ip = _FakeIP(tmp_path, raises=ValueError("E" * 500))
        book.ip = ip
        assert book.ensure("甲") is None
        assert len(book.failed["甲"]) == 200 and book.failed["甲"].startswith("EEEE")


class TestEnsureAllAndReport:
    def test_ensure_all(self, tmp_path):
        ip = _FakeIP(tmp_path)
        book = CharacterBook(tmp_path / "ch", image_provider=ip)
        script = {"shots": [{"characters": ["林越", "月白"]}],
                  "character_profiles": {"林越": {"outfit": "青衫"}}}
        res = book.ensure_all(script, default_extra="统一画风")
        assert set(res["ok"]) == {"林越", "月白"} and len(res["ok"]) == 2
        assert res["failed"] == {} and res["skipped"] == []
        assert len(ip.calls) == 2
        assert all("统一画风" in c["prompt"] for c in ip.calls)

    def test_ensure_all_failures_and_skipped(self, tmp_path):
        ip = _FakeIP(tmp_path, raises=RuntimeError("模型挂了"))
        book = CharacterBook(tmp_path / "ch", image_provider=ip)
        res = book.ensure_all({"shots": [{"characters": ["甲", "乙"]}]})
        assert res["ok"] == [] and set(res["failed"]) == {"甲", "乙"} and res["skipped"] == []

        # 模拟 ensure 返回 None 却没记 failed → 进 skipped
        book2 = CharacterBook(tmp_path / "ch2", image_provider=ip)

        def fake_ensure(name, description="", extra=""):
            if name == "乙":
                return None
            p = book2.dir / (name + ".png")
            p.write_bytes(b"x" * 2048)
            return p

        book2.ensure = fake_ensure
        res2 = book2.ensure_all({"shots": [{"characters": ["甲", "乙"]}]})
        assert res2["ok"] == ["甲"] and res2["skipped"] == ["乙"] and res2["failed"] == {}

    def test_report(self, book, tmp_path):
        ip = _FakeIP(tmp_path)
        book.ip = ip
        dst = book.ensure("甲")
        book.failed["乙"] = "没有图像插件"
        rep = book.report()
        assert rep["dir"] == str(book.dir)
        assert rep["cached"] == {"甲": str(dst)}
        assert rep["failed"] == {"乙": "没有图像插件"}
        # 返回的是副本，外部修改不影响内部
        rep["failed"]["丙"] = "x"
        assert "丙" not in book.failed
