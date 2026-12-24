# -*- coding: utf-8 -*-
"""文字校验（A）与文字合成（B）的单元测试。

为什么测：
    A 的判定逻辑一旦写错，会把「错字图」判成通过 —— 交付就出事故，而且没人发现；
    B 的四边形排序/解析一旦错，文字会贴歪或镜像，人眼一眼看出但脚本不报错。
    两个都是「静默出错」型风险，必须用测试钉死。
"""
import sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "ops"))


# ---------------- A：文字校验 ----------------
def test_normalize_strips_punct_and_space():
    from 文字校验重抽 import normalize

    assert normalize("你笑起来，很好看！") == "你笑起来很好看"
    assert normalize("  明天 老地方见 \n") == "明天老地方见"


def test_check_text_pass_and_fail(monkeypatch):
    from 文字校验重抽 import check_text

    monkeypatch.setattr("文字校验重抽.ocr_text", lambda p: ("你笑起来很好看", 0.96))
    ok = check_text("fake.png", "你笑起来很好看")
    assert ok["ok"] is True and ok["score"] == 0.96

    bad = check_text("fake.png", "明天老地方见")
    assert bad["ok"] is False


def test_check_text_tolerates_ocr_noise(monkeypatch):
    """OCR 多识别到纸张上其他字，不应判失败。"""
    from 文字校验重抽 import check_text

    monkeypatch.setattr("文字校验重抽.ocr_text",
                        lambda p: ("你笑起来很好看 2024.11.20", 0.9))
    assert check_text("fake.png", "你笑起来很好看")["ok"] is True


def test_similar_tolerates_one_char_error():
    from 文字校验重抽 import _similar

    assert _similar("明天老地方见", "明天老地方贝") is True   # 1 字错
    assert _similar("明天老地方见", "完全不相关啊") is False


# ---------------- B：文字合成 ----------------
def test_order_points_returns_tl_tr_br_bl():
    from 文字道具合成 import order_points

    pts = [(100, 100), (10, 10), (10, 100), (100, 10)]   # 乱序
    out = order_points(pts)
    assert tuple(out[0]) == (10, 10)      # 左上
    assert tuple(out[1]) == (100, 10)     # 右上
    assert tuple(out[2]) == (100, 100)    # 右下
    assert tuple(out[3]) == (10, 100)     # 左下


def test_parse_quad_accepts_chinese_semicolon():
    from 文字道具合成 import parse_quad

    q = parse_quad("10,20；110,20; 110,60; 10,60")
    assert q.shape == (4, 2)
    assert tuple(q[0]) == (10, 20)


def test_handwrite_mask_shape_and_ink():
    import pytest
    from 文字道具合成 import handwrite_mask

    quad = np.array([[0, 0], [400, 0], [400, 120], [0, 120]], dtype="float32")
    try:
        mask, (w, h) = handwrite_mask("明天老地方见", quad, "", seed=1,
                                      line_hint=(400, 100, 7), jitter=0.5)
    except SystemExit as exc:  # CI（Linux）没有 Windows 中文字体 → 这条只测字体无关的几何
        pytest.skip("环境没有可用中文字体：%s" % exc)
    assert (w, h) == (400, 120)
    assert mask.shape == (120, 400)
    assert 0.0 < mask.max() <= 1.0
    assert mask.sum() > 100          # 真的画上了字（不是全黑）


def test_compose_keeps_background_outside_text():
    from 文字道具合成 import compose

    bg = np.full((200, 300, 3), 240, dtype=np.uint8)      # 亮纸
    quad = np.array([[40, 40], [260, 40], [260, 140], [40, 140]], dtype="float32")
    alpha = np.zeros((60, 200), dtype=np.float32)
    alpha[20:40, 20:180] = 1.0                            # 中间一条墨迹
    out = compose(bg, quad, alpha, (40, 30, 120), warp=0)
    assert out.shape == bg.shape
    # 文字区域应明显比纸暗
    assert out[80:100, 100:200].mean() < 200
    # 文字区域外应基本保持纸色
    assert out[0:20, 0:20].mean() > 230


def test_erase_text_keeps_shape():
    """擦字不应改变尺寸（inpaint 只改内容）。"""
    from 文字道具合成 import erase_text

    bg = np.full((100, 200, 3), 220, dtype=np.uint8)
    box = np.array([[20, 20], [180, 20], [180, 70], [20, 70]], dtype="float32")
    out = erase_text(bg, [box])
    assert out.shape == bg.shape

# ---------------- T2：图生图改写 + 门禁 ----------------
def test_rewrite_with_gate_stops_on_first_pass(tmp_path, monkeypatch):
    """第一次就通过时不应继续重抽（省钱）。"""
    import 文字改写 as rw

    calls = {"n": 0}

    def fake_once(image, text, out_path, *a, **kw):
        calls["n"] += 1
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"fake")
        return Path(out_path)

    monkeypatch.setattr(rw, "rewrite_once", fake_once)
    monkeypatch.setattr(rw, "check_text", lambda p, e: {"ok": True, "recognized": e, "score": 1.0})
    s = rw.rewrite_with_gate("img.png", "明天老地方见", out_dir=str(tmp_path / "o"), tries=4)
    assert s["ok"] is True
    assert calls["n"] == 1
    assert (tmp_path / "o" / "rewrite_log.jsonl").exists()


def test_rewrite_with_gate_retries_until_pass(tmp_path, monkeypatch):
    """前两次字不对 → 继续重抽，第三次通过。"""
    import 文字改写 as rw

    calls = {"n": 0}
    verdicts = [False, False, True]

    def fake_once(image, text, out_path, *a, **kw):
        calls["n"] += 1
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"fake")
        return Path(out_path)

    monkeypatch.setattr(rw, "rewrite_once", fake_once)
    monkeypatch.setattr(rw, "check_text",
                        lambda p, e: {"ok": verdicts[calls["n"] - 1], "recognized": "x", "score": 0.5})
    s = rw.rewrite_with_gate("img.png", "明天老地方见", out_dir=str(tmp_path / "o"), tries=4)
    assert s["ok"] is True
    assert calls["n"] == 3


def test_rewrite_with_gate_all_fail(tmp_path, monkeypatch):
    """全失败时 ok=False（调用方应退回 T3 合成兜底）。"""
    import 文字改写 as rw

    monkeypatch.setattr(rw, "rewrite_once",
                        lambda image, text, out_path, *a, **kw: Path(out_path))
    monkeypatch.setattr(rw, "check_text", lambda p, e: {"ok": False, "recognized": "", "score": 0.0})
    s = rw.rewrite_with_gate("img.png", "明天老地方见", out_dir=str(tmp_path / "o"), tries=2)
    assert s["ok"] is False
    assert s["tries"] == 2
