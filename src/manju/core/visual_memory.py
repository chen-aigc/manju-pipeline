# -*- coding: utf-8 -*-
"""视觉特征记忆：用图片向量做角色一致性校验。

和其它一致性方案的差别：
    consistency.py    aHash 比像素结构——换个人但构图一样也能过
    本模块            比语义向量——能识别「这不是同一个人」

工作方式：
    1. 角色定妆照算一个基准向量（首次生成时缓存到 chapter_dir/characters/*.vec.json）
    2. 每次出图后算这一镜的向量，和各角色基准比对
    3. 相似度低于阈值 → 说明「画出来的是别人」→ 报 WARN / FAIL

模型选择：
    OFA-Sys/chinese-clip-vit-base-patch16  中文 CLIP，约 400MB
    维度 512，CPU 上每张图约 50-100ms

为什么不做「全图比对」：
    同一角色的不同镜头，景别、姿势、光线全都不一样，
    整图向量天然就会差很远。所以比对的是「和定妆照的相似度」，
    阈值也就只能定得比较宽（0.75/0.65），用来抓大的错（换脸、换人），
    抓不到小的错（发丝走向）。
"""
import json
import os
import time
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

_MODEL = None
_MODEL_NAME = os.environ.get(
    "VL_LOCAL_MODEL", "OFA-Sys/chinese-clip-vit-base-patch16")


def _cache_dir():
    """模型缓存目录。

    __file__ = <root>/src/manju/core/visual_memory.py
    dirname ×4 = <root>  →  <root>/models
    """
    here = os.path.abspath(__file__)
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(here))))
    return os.environ.get("ST_CACHE_DIR") or os.path.join(root, "models")


def _local_model_path():
    """从 HF 缓存目录里找出模型快照路径。

    不直接用 repo id 加载：那样每次都会联网查 commit，
    网络不好时重试 5 次就把流程卡死。
    这里直接定位到 snapshots/<hash>/，后续全部离线。
    """
    repo = "models--" + _MODEL_NAME.replace("/", "--")
    root = Path(_cache_dir()) / repo
    snaps = root / "snapshots"
    if not snaps.exists():
        return None
    for d in sorted(snaps.iterdir()):
        if not d.is_dir():
            continue
        if any(d.glob("*.bin")) or any(d.glob("*.safetensors")):
            return d
    return None


def _load_model():
    """惰性加载中文 CLIP（transformers 直接加载，走本地路径）。"""
    global _MODEL
    if _MODEL is not None:
        return _MODEL

    from transformers import ChineseCLIPModel, ChineseCLIPProcessor

    path = _local_model_path()
    if path is None:
        raise RuntimeError(
            f"视觉模型未缓存：{_MODEL_NAME}\n首次运行需要联网下载一次（约 700MB）")

    model = ChineseCLIPModel.from_pretrained(str(path),
                                             local_files_only=True)
    proc = ChineseCLIPProcessor.from_pretrained(str(path),
                                                local_files_only=True)
    model.eval()
    _MODEL = (model, proc)
    return _MODEL


def available():
    """模型是否已缓存到本地（缓存了才算可用，避免运行时才报错）。"""
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError:
        return False
    return _local_model_path() is not None


def image_vector(path):
    """一张图 → 归一化向量（list[float]）。"""
    p = Path(path)
    if not p.exists():
        return None

    import torch
    from PIL import Image

    model, proc = _load_model()
    img = Image.open(p).convert("RGB")

    with torch.no_grad():
        inputs = proc(images=img, return_tensors="pt")
        out = model.get_image_features(**inputs)
        # 不同 transformers 版本返回类型不一致：
        #   旧版 → torch.Tensor
        #   新版 → BaseModelOutputWithPooling（特征在 .pooler_output / [0]）
        feats = out if isinstance(out, torch.Tensor) else getattr(
            out, "pooler_output", None)
        if feats is None:
            feats = out[0] if isinstance(out, (tuple, list)) else out.last_hidden_state[:, 0]
        feats = feats / feats.norm(dim=-1, keepdim=True)

    return [float(x) for x in feats[0].tolist()]


def cosine(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    if np is not None:
        va = np.asarray(a, dtype="float32")
        vb = np.asarray(b, dtype="float32")
        na = float(np.linalg.norm(va))
        nb = float(np.linalg.norm(vb))
        if na == 0 or nb == 0:
            return 0.0
        return float(np.dot(va, vb) / (na * nb))
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


class CharacterVisualMemory:
    """角色视觉基准库。

    存储：chapter_dir/characters/<角色名>.vec.json
        {"model": "...", "dim": 512, "vector": [...], "source": "照片路径"}
    """

    def __init__(self, chars_dir):
        self.dir = Path(chars_dir)
        self.dir.mkdir(parents=True, exist_ok=True)

    def _vec_path(self, name):
        safe = "".join(c for c in str(name)
                       if c not in '\\/:*?"<>|').strip() or "unknown"
        return self.dir / (f"{safe}.vec.json")

    # ---------------- 基准 ----------------
    def get_or_build(self, name, portrait_path):
        """取角色基准向量，没有就现算并缓存。"""
        p = self._vec_path(name)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if data.get("vector") and data.get("model") == _MODEL_NAME:
                    return list(data["vector"])
            except Exception:  # noqa: BLE001
                pass

        vec = image_vector(portrait_path)
        if not vec:
            return None

        try:
            p.write_text(json.dumps({
                "model": _MODEL_NAME,
                "dim": len(vec),
                "vector": vec,
                "source": str(portrait_path),
                "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }, ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return vec

    # ---------------- 校验 ----------------
    def check(self, shot_image, expectations, warn=0.75, fail=0.65):
        """检查一张图里各角色和基准的相似度。

        Args:
            shot_image:   这一镜的成品图
            expectations: {角色名: 定妆照路径}
            warn/fail:    阈值

        Returns:
            [{"character":..., "sim":..., "level":...}, ...]
            level: OK / WARN / FAIL
        """
        if not expectations:
            return []

        vec = image_vector(shot_image)
        if vec is None:
            return []

        out = []
        for name, portrait in expectations.items():
            base = self.get_or_build(name, portrait)
            if not base:
                continue
            sim = cosine(vec, base)
            level = "OK"
            if sim < float(fail):
                level = "FAIL"
            elif sim < float(warn):
                level = "WARN"
            out.append({"character": name, "sim": round(sim, 4),
                        "level": level})
        return out
