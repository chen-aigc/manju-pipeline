# -*- coding: utf-8 -*-
"""人脸身份一致性校验：判断「画出来的是不是同一个人」。

为什么不用 CLIP：
    实测（本项目的真实数据）：
        月白_1 vs 月白_2（同一人）      → 0.9212
        林越   vs 月白  （不同人）      → 0.7944
    同一人和不同人的差距只有 0.13，
    而生成图对两个人的相似度分别是 0.70 / 0.72——几乎一样。
    CLIP 学的是「图文语义对齐」，不是「这是谁的脸」。

为什么用 InsightFace：
    ArcFace 系模型专门做「人脸身份」任务，
    同一个人不同角度/表情/光照的余弦相似度通常 0.6+，
    不同人的相似度通常 0.1-0.3，区分度是数量级的。

工作方式：
    1. 从定妆照里检出人脸，算出 512 维身份向量（一次，缓存）
    2. 每张生成图检出人脸，和基准比对
    3. 相似度 < 阈值 → 判定「不是这个角色」

已知限制（保留在这里，避免以后忘了）：
    · 侧脸、背影、大远景 检不出人脸 → 这一镜跳过校验，不能算通过
    · 水墨/国漫风格化人脸可能检不出 → 需要实测
    · 双人图只能检出脸最大的那个 → 多角色镜需要额外处理
"""
import json
import os
import time
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

_APP = None
_APP_MODEL = None

# 可选模型包（InsightFace 官方 model-zoo）
#   buffalo_l  281MB  ResNet100  精度最高，慢，小脸检出好
#   buffalo_s   ~100MB ResNet50  精度 99.5%，快 3-4 倍
# 两个可以共存于 models/models/ 下，按需切换，互不影响
DEFAULT_MODEL = "buffalo_s"
KNOWN_MODELS = ("buffalo_l", "buffalo_s", "buffalo_m", "buffalo_sc")


def _cache_dir():
    here = os.path.abspath(__file__)
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(here))))
    return os.environ.get("INSIGHTFACE_HOME") or os.path.join(root, "models")


def _model_name():
    """当前使用的模型包名（可运行时切换）。"""
    from .. import config
    name = (getattr(config, "FACE_MODEL", "") or
            os.environ.get("FACE_MODEL") or DEFAULT_MODEL)
    return str(name).strip() or DEFAULT_MODEL


def _model_dir(name=None):
    """某个模型包的已下载目录。"""
    return Path(_cache_dir()) / "models" / (name or _model_name())


def _load_app():
    """惰性加载 InsightFace，支持按模型名切换。"""
    global _APP, _APP_MODEL

    name = _model_name()
    # 已经加载过同一个模型就直接复用
    if _APP is not None and _APP_MODEL == name:
        return _APP

    from insightface.app import FaceAnalysis

    app = FaceAnalysis(
        name=name,
        root=_cache_dir(),
        providers=["CPUExecutionProvider"],
        allowed_modules=["detection", "recognition"],
    )
    # det_size=(640, 640) 是官方推荐值；再大会慢，再小人脸检不出
    app.prepare(ctx_id=-1, det_size=(640, 640))
    _APP = app
    _APP_MODEL = name
    return _APP


def available():
    """依赖装好了、且当前模型包已下载到本地，才认为可用。"""
    try:
        import insightface  # noqa: F401
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return _model_dir().exists()


def downloaded_models():
    """列出已经下载到本地的模型包（用于在 l / s 之间切换）。"""
    base = Path(_cache_dir()) / "models"
    if not base.exists():
        return []
    return sorted(d.name for d in base.iterdir()
                  if d.is_dir() and any(d.glob("*.onnx")))


def _read_image(path):
    import cv2
    p = Path(path)
    if not p.exists():
        return None
    # cv2.imread 不认中文路径，用 imdecode 绕过
    buf = np.frombuffer(p.read_bytes(), dtype=np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def faces_in(path):
    """检出一张图里的所有人脸。

    Returns:
        [{"vec": [...512 float], "bbox": [x,y,w,h], "det_score": float}, ...]
        按人脸面积从大到小排。
    """
    img = _read_image(path)
    if img is None:
        return []

    app = _load_app()
    faces = app.get(img)
    out = []
    for f in faces:
        emb = getattr(f, "normed_embedding", None)
        if emb is None:
            emb = getattr(f, "embedding", None)
        if emb is None:
            continue
        x1, y1, x2, y2 = [float(v) for v in f.bbox]
        out.append({
            "vec": [float(v) for v in emb],
            "bbox": [x1, y1, x2 - x1, y2 - y1],
            "area": (x2 - x1) * (y2 - y1),
            "det_score": float(getattr(f, "det_score", 0.0)),
        })
    out.sort(key=lambda x: -x["area"])
    return out


def cosine(a, b):
    """余弦相似度（numpy 版，超快）。

        有 numpy 用向量化，没有就退回纯 Python 逐项算。
        长度不一致直接返回 0（不报错，避免一条坏数据拖垮整批）。

    Args:
        a: 向量 1（list[float]）
        b: 向量 2（list[float]）

    Returns:
        [-1, 1] 之间的相似度。
    """
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype="float32")
    vb = np.asarray(b, dtype="float32")
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


class FaceIdentityMemory:
    """角色人脸基准库。

    存储：chapter_dir/chars/<角色名>.face.json
        {"model": "...", "vector": [...], "source": "...", "det_score": ...}
    """

    def __init__(self, chars_dir):
        self.dir = Path(chars_dir)
        self.dir.mkdir(parents=True, exist_ok=True)

    def _vec_path(self, name):
        safe = "".join(c for c in str(name)
                       if c not in '\\/:*?"<>|').strip() or "unknown"
        return self.dir / (f"{safe}.face.json")

    # ---------------- 基准 ----------------
    def get_or_build(self, name, portrait_path):
        """取角色人脸基准。没有就现算并缓存。

        Returns:
            dict 或 None（定妆照里检不出人脸）
        """
        p = self._vec_path(name)
        cur_model = _model_name()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                # 换了模型包，旧向量不可比，必须重算
                if data.get("vector") and data.get("model") == cur_model:
                    return data
            except Exception:  # noqa: BLE001
                pass

        faces = faces_in(portrait_path)
        if not faces:
            return None

        best = faces[0]     # 面积最大的那张
        data = {
            "model": cur_model,
            "vector": best["vec"],
            "source": str(portrait_path),
            "det_score": round(best["det_score"], 4),
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        try:
            p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return data

    # ---------------- 校验 ----------------
    def check(self, shot_image, expectations, warn=0.45, fail=0.32):
        """检查生成图里各角色的人脸相似度。

        Args:
            shot_image:   这一镜的成品图
            expectations: {角色名: 定妆照路径}
            warn/fail:    阈值（ArcFace 常用 0.45 是 WARN、0.32 是 FAIL）

        Returns:
            (results, detected_count)
            results: [{"character":..., "sim":..., "level":...}, ...]
        """
        if not expectations:
            return [], 0

        faces = faces_in(shot_image)
        if not faces:
            # 检不出人脸（侧脸/背影/大远景），不算失败，交给调用方判断
            return [], 0

        out = []
        for name, portrait in expectations.items():
            base = self.get_or_build(name, portrait)
            if not base:
                continue
            # 和画面里所有检出的人脸取最高分
            best = max(cosine(f["vec"], base["vector"]) for f in faces)
            level = "OK"
            if best < float(fail):
                level = "FAIL"
            elif best < float(warn):
                level = "WARN"
            out.append({"character": name, "sim": round(best, 4),
                        "level": level})
        return out, len(faces)
