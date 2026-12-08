# -*- coding: utf-8 -*-
"""素材托管（core/media_upload）的单元测试。

为什么单独测：
    这一层决定「素材会不会被放到公网上」，是安全边界。
    两种模式都要验证：
      · oss        上传 → 签名 URL（有效期）→ 用完删对象；不装 oss2 时其它形态照常
      · public_dir 默认不可用；必须显式开开关才生效
      · 清理由 cleanup() 统一负责（失败只打印不抛）
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from manju import config  # noqa: E402
from manju.core import media_upload as mu  # noqa: E402


def _reset(monkeypatch):
    for k in ("LIPSYNC_UPLOAD_MODE", "LIPSYNC_ALLOW_PUBLIC_UPLOAD",
              "LIPSYNC_PUBLIC_DIR", "LIPSYNC_PUBLIC_URL",
              "LIPSYNC_OSS_ENDPOINT", "LIPSYNC_OSS_BUCKET",
              "LIPSYNC_OSS_ACCESS_KEY_ID", "LIPSYNC_OSS_ACCESS_KEY_SECRET",
              "LIPSYNC_OSS_PREFIX", "LIPSYNC_OSS_EXPIRES"):
        monkeypatch.setattr(config, k, "", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_PREFIX", "manju-lipsync/", raising=False)
    mu.cleanup()


# ---------------------------------------------------------------- 模式选择
def test_mode_empty_by_default(monkeypatch):
    _reset(monkeypatch)
    assert mu.mode() == ""
    assert mu.available() is False
    assert "未配置" in mu.describe()


def test_mode_public_dir_requires_switch(monkeypatch, tmp_path):
    _reset(monkeypatch)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", str(tmp_path), raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", "https://cdn.example/x", raising=False)
    # 没开开关 → 不可用
    assert mu.mode() == ""
    monkeypatch.setattr(config, "LIPSYNC_ALLOW_PUBLIC_UPLOAD", "1", raising=False)
    assert mu.mode() == "public_dir"


def test_mode_prefers_oss_when_configured(monkeypatch):
    _reset(monkeypatch)
    monkeypatch.setattr(config, "LIPSYNC_ALLOW_PUBLIC_UPLOAD", "1", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", "/tmp/x", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", "https://cdn.example/x", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ENDPOINT", "oss.example.com", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_BUCKET", "b", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ACCESS_KEY_ID", "k", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ACCESS_KEY_SECRET", "s", raising=False)
    # 自动判断时 OSS 优先（更安全）
    assert mu.mode() == "oss"


# ---------------------------------------------------------------- OSS
def test_oss_publish_signs_and_cleanup(monkeypatch, tmp_path):
    _reset(monkeypatch)
    monkeypatch.setattr(config, "LIPSYNC_UPLOAD_MODE", "oss", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ENDPOINT", "oss.example.com", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_BUCKET", "bucket1", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ACCESS_KEY_ID", "ak", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ACCESS_KEY_SECRET", "sk", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_EXPIRES", "600", raising=False)

    calls = {"put": [], "sign": [], "delete": []}

    class FakeBucket:
        def __init__(self, auth, endpoint, bucket):
            self.endpoint, self.bucket = endpoint, bucket

        def put_object_from_file(self, key, path):
            calls["put"].append((key, Path(path).name))
            assert Path(path).exists()

        def sign_url(self, method, key, expires):
            calls["sign"].append((method, key, expires))
            return "https://%s.%s/%s?sig=x" % (self.bucket, self.endpoint, key)

        def delete_object(self, key):
            calls["delete"].append(key)

    fake = type(sys)("oss2")
    fake.Auth = lambda ak, sk: ("auth", ak, sk)
    fake.Bucket = FakeBucket
    monkeypatch.setitem(sys.modules, "oss2", fake)

    video = tmp_path / "chapter_001.mp4"
    video.write_bytes(b"v")
    url = mu.publish(video, prefix_hint="chapter_001")

    assert url.startswith("https://bucket1.oss.example.com/manju-lipsync/")
    assert ".mp4" in url
    assert calls["put"], "必须真的上传"
    assert calls["sign"][0][0] == "GET"
    assert calls["sign"][0][2] == 600                    # 有效期来自配置

    mu.cleanup()
    assert calls["delete"], "用完必须删对象，不留长期文件"
    assert mu.pending() == []


def test_oss_not_installed_gives_clear_error(monkeypatch, tmp_path):
    """没装 oss2 时，报错要能指向装包，而不是 No module named。"""
    _reset(monkeypatch)
    monkeypatch.setattr(config, "LIPSYNC_UPLOAD_MODE", "oss", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ENDPOINT", "oss.example.com", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_BUCKET", "b", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ACCESS_KEY_ID", "k", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_OSS_ACCESS_KEY_SECRET", "s", raising=False)
    monkeypatch.setitem(sys.modules, "oss2", None)      # 模拟未安装

    v = tmp_path / "a.mp4"
    v.write_bytes(b"v")
    try:
        mu.publish(v)
    except Exception as exc:  # noqa: BLE001
        assert "oss2" in str(exc).lower() or "ModuleNotFound" in type(exc).__name__
    else:  # pragma: no cover
        raise AssertionError("未装 oss2 时必须报错")


# ------------------------------------------------------------- 公网目录
def test_public_dir_publish_and_cleanup(monkeypatch, tmp_path):
    _reset(monkeypatch)
    pub = tmp_path / "public"
    monkeypatch.setattr(config, "LIPSYNC_UPLOAD_MODE", "public_dir", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_ALLOW_PUBLIC_UPLOAD", "1", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", str(pub), raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", "https://cdn.example/lipsync", raising=False)

    v = tmp_path / "x.mp4"
    v.write_bytes(b"v")
    url = mu.publish(v)
    assert url.startswith("https://cdn.example/lipsync/")
    assert len(list(pub.iterdir())) == 1

    mu.cleanup()
    assert list(pub.iterdir()) == []


def test_public_dir_refuses_without_switch(monkeypatch, tmp_path):
    _reset(monkeypatch)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_DIR", str(tmp_path), raising=False)
    monkeypatch.setattr(config, "LIPSYNC_PUBLIC_URL", "https://cdn.example/x", raising=False)
    monkeypatch.setattr(config, "LIPSYNC_UPLOAD_MODE", "", raising=False)
    # 强制走 public_dir 分支也不该放行
    monkeypatch.setattr(config, "LIPSYNC_UPLOAD_MODE", "public_dir", raising=False)
    v = tmp_path / "x.mp4"
    v.write_bytes(b"v")
    try:
        mu.publish(v)
    except RuntimeError as exc:
        assert "LIPSYNC_ALLOW_PUBLIC_UPLOAD" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("没开开关必须拒绝")
