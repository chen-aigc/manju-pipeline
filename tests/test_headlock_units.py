# -*- coding: utf-8 -*-
"""补测：headlock.profile / masker / skeleton（头部参数、蒙版、骨架）。

全部离线：只使用 PIL 生成/读取临时图片，不调用 ComfyUI。
"""
from PIL import Image

from manju.headlock import masker, profile, skeleton


# --------------------------------------------------------------------------- profile
class TestProfile:
    def test_get_profile_defaults_and_copy(self):
        p = profile.get_profile("中景", 1)
        assert p == profile.PROFILES["中景"]
        p["cx"] = 0.9
        assert profile.PROFILES["中景"]["cx"] == 0.5          # 返回副本，不污染常量表
        # 未知景别退回中景
        assert profile.get_profile("不存在", 1) == profile.PROFILES["中景"]

    def test_pair_profile_and_unknown(self):
        assert profile.get_profile("特写", 2) == profile.PAIR_PROFILES["中景"]   # 双人没有特写
        assert profile.get_profile("过肩", 2) == profile.PAIR_PROFILES["过肩"]
        assert profile.get_profile("远景", 3) == profile.PAIR_PROFILES["远景"]   # >=2 都走双人表
        assert profile.PROFILES["空镜"]["count"] == 0 and profile.PROFILES["死物"]["count"] == 0

    def test_expression_offsets(self):
        base = profile.PROFILES["中景"]
        for expr, off in profile.EXPRESSION_OFFSETS.items():
            p = profile.get_profile("中景", 1, expr)
            assert p["cy"] == base["cy"] + off["cy"] and p["cx"] == base["cx"]
        assert profile.get_profile("中景", 1, "未知表情") == base

    def test_describe(self):
        s = profile.describe(profile.PROFILES["中景"])
        assert "头 (0.50, 0.26) 大 0.155 人数 1" in s and "配角" not in s
        s2 = profile.describe(profile.PAIR_PROFILES["中景"])
        assert "人数 2" in s2 and "配角 (0.67, 0.27) 大 0.145" in s2


# --------------------------------------------------------------------------- masker
class TestMasker:
    def test_head_box_first_and_second(self):
        prof = {"cx": 0.5, "cy": 0.5, "size": 0.2, "count": 1}
        box = masker.head_box(prof, 1000, 1000, first=True)
        assert box == (378, 356, 621, 644)
        prof2 = {"cx": 0.3, "cy": 0.3, "size": 0.1, "count": 2, "second": (0.7, 0.4, 0.2)}
        b2 = masker.head_box(prof2, 1000, 1000, first=False)
        # second: cx=.7 -> 700, head_h=200, head_w=156, pad 43.68/44
        assert b2 == (578, 256, 821, 544)
        # 越界裁剪
        edge = {"cx": 0.0, "cy": 0.0, "size": 0.5, "count": 1}
        x0, y0, x1, y1 = masker.head_box(edge, 100, 100)
        assert x0 == 0 and y0 == 0 and x1 <= 100 and y1 <= 100
        far = {"cx": 1.0, "cy": 1.0, "size": 0.01, "count": 1}
        x0, y0, x1, y1 = masker.head_box(far, 100, 100)
        assert 0 <= x0 <= x1 <= 100 and 0 <= y0 <= y1 <= 100

    def test_make_mask_shape_center_and_blur(self, tmp_path):
        prof = {"cx": 0.5, "cy": 0.5, "size": 0.2, "count": 1}
        m = masker.make_mask(prof, 200, 200, blur=0)
        assert m.mode == "L" and m.size == (200, 200)
        assert m.getpixel((100, 100)) == 255 and m.getpixel((0, 0)) == 0
        # 圆内和框边界：head_box 为 (75,71,124,128)；中心白，角落黑
        assert m.getpixel((75, 100)) == 255

        # blur > 0 后边缘变灰，但中心仍亮
        mb = masker.make_mask(prof, 200, 200, blur=5)
        assert 0 < mb.getpixel((0, 0)) < 255 or mb.getpixel((75, 71)) < 255
        assert mb.getpixel((100, 100)) > 200

        # expand 扩大白色范围
        small = masker.make_mask(prof, 200, 200, blur=0, expand=0)
        big = masker.make_mask(prof, 200, 200, blur=0, expand=0.5)
        assert big.getpixel((75, 100)) >= small.getpixel((75, 100))
        cnt_small = sum(1 for p in small.getdata() if p)
        cnt_big = sum(1 for p in big.getdata() if p)
        assert cnt_big > cnt_small > 0

        out = tmp_path / "sub" / "mask.png"
        masker.make_mask(prof, 200, 200, blur=0, out_path=str(out))
        assert out.exists() and Image.open(out).mode == "RGB"

    def test_make_mask_two_people_and_no_second(self):
        prof = {"cx": 0.3, "cy": 0.3, "size": 0.1, "count": 2, "second": (0.7, 0.4, 0.2)}
        m = masker.make_mask(prof, 1000, 1000, blur=0)
        assert m.getpixel((300, 250)) == 255        # 主角附近
        assert m.getpixel((700, 350)) == 255        # 配角附近
        # count=2 但缺 second → 只画主角
        prof_ns = {"cx": 0.3, "cy": 0.3, "size": 0.1, "count": 2}
        m2 = masker.make_mask(prof_ns, 1000, 1000, blur=0)
        assert m2.getpixel((700, 350)) == 0

    def test_verify(self, tmp_path):
        prof = {"cx": 0.5, "cy": 0.5, "size": 0.2, "count": 1}
        out = tmp_path / "verify.png"
        img = masker.verify(prof, 120, 120, out_path=str(out))
        assert img.mode == "RGB" and img.size == (120, 120)
        assert out.exists() and Image.open(out).size == (120, 120)
        # 有骨架图时以骨架为底
        sk = tmp_path / "sk.png"
        Image.new("RGB", (120, 120), (0, 255, 0)).save(sk)
        img2 = masker.verify(prof, 120, 120, skeleton_path=str(sk))
        assert img2.getpixel((0, 0)) == (0, 255, 0) or img2.getpixel((0, 0))[1] > 0


# --------------------------------------------------------------------------- skeleton
class TestSkeleton:
    def test_head_points_front(self):
        pts = skeleton.head_points(0.5, 0.5, 0.2, 1000, 1000, "front", shoulder_w=2.0)
        # head_h=200, head_w=156, px=py=500
        assert pts[0] == (500, 520) and pts[1] == (500, 604)
        assert pts[14][0] < 500 and pts[15][0] > 500
        assert pts[14][1] == pts[15][1] and pts[16][1] == pts[17][1]
        assert abs(pts[14][0] - (500 - 156 * 0.20)) < 1e-6
        assert pts[16][0] == 500 - 156 * 0.52 and pts[17][0] == 500 + 156 * 0.52
        assert pts[2][0] == 500 - 156 and pts[5][0] == 500 + 156   # shoulder_w=2.0 → ±head_w

    def test_head_points_facings(self):
        kw = dict(cx=0.5, cy=0.5, size=0.2, w=1000, h=1000)
        left = skeleton.head_points(**kw, facing="left")
        assert left[16] is not None and left[17] is None
        assert left[14][0] < left[15][0] < 500
        right = skeleton.head_points(**kw, facing="right")
        assert right[16] is None and right[17] is not None
        assert right[14][0] > 500 - 1 and right[15][0] > right[14][0]
        back = skeleton.head_points(**kw, facing="back")
        assert back[14] is None and back[15] is None and back[16] and back[17]
        unknown = skeleton.head_points(**kw, facing="weird")
        assert unknown[14] is None and unknown[15] is None     # 非 front/left/right 走背面

    def test_draw_head_skeleton_skips_none(self):
        img = Image.new("RGB", (100, 100), (0, 0, 0))
        pts = {0: (50, 50), 1: None, 14: None, 2: (30, 70), 5: (70, 70)}
        out = skeleton.draw_head_skeleton(img, pts, stick=3, radius=2)
        assert out is img and img.getpixel((50, 50)) != (0, 0, 0)
        assert img.getpixel((30, 70)) != (0, 0, 0)

    def test_make_skeleton_count_variants(self, tmp_path):
        prof0 = profile.get_profile("空镜", 1)
        out0 = tmp_path / "a" / "zero.png"
        img0 = skeleton.make_skeleton(prof0, 120, 120, out_path=str(out0))
        assert img0.size == (120, 120) and out0.exists()
        assert set(img0.getdata()) == {(0, 0, 0)}

        prof1 = profile.get_profile("近景", 1)
        out1 = tmp_path / "one.png"
        img1 = skeleton.make_skeleton(prof1, 200, 300, facing="front", out_path=str(out1))
        assert out1.exists() and any(p != (0, 0, 0) for p in img1.getdata())
        # 主角在画面中间附近有非黑像素
        assert any(img1.getpixel((x, y)) != (0, 0, 0) for x in range(80, 120) for y in range(50, 150))

        prof2 = profile.PAIR_PROFILES["中景"]
        img2 = skeleton.make_skeleton(prof2, 200, 300, out_path=None)
        assert any(p != (0, 0, 0) for p in img2.getdata())

    def test_constants(self):
        assert 0 in skeleton.C and 17 in skeleton.C
        assert (1, 0) in skeleton.LIMBS and (14, 16) in skeleton.LIMBS
