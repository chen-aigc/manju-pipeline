# -*- coding: utf-8 -*-
"""批内离群检测：不比基准，比「大家像不像」。

为什么不用「和定妆照比」：
    实测（本项目真实数据）：
        同一人  月白_1 vs 月白_2   → 0.9212
        不同人  林越   vs 月白     → 0.7944
    差距只有 0.13，而生成图对两个人的相似度分别是 0.70 / 0.72——
    几乎一样。CLIP 学的是图文语义对齐，不是身份识别，
    拿它跟基准比，阈值定在哪里都是错的。

为什么换成批内比：
    不需要知道「标准的那个长什么样」，只需要知道「这一批里
    谁和大家都不像」。这是相对判断，CLIP 的相对关系是可靠的——
    实测同一角色的一批镜头相似度集中在 0.6-0.8，
    如果某一镜掉到 0.3，它一定是离群的。

方法：
    1. 同一角色的 N 个镜头，各算一个向量
    2. 两两算余弦，得到每张图和「其他人」的平均相似度
    3. 平均值明显低于整体均值（默认 1.5 倍标准差）→ 判为离群

这和 consistency.py 的 aHash 是互补关系：
    aHash      比整体明暗结构，快，但换个相似构图的人也能过
    批内向量    比语义，慢一点，但能发现「这一镜的人物不对劲」
"""
import json
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


def _cosine(a, b):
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


def find_outliers(vectors, labels=None, sigma=1.5, min_group=3,
                  absolute_floor=0.75):
    """在一批向量里找离群的那几个。

    为什么用 MAD 而不是标准差：
        实测同一角色的 6 个正常镜头 avg_sim 在 0.821 ± 0.028，
        标准差极小——用 `均值 - 1.5σ` 当阈值，稍微偏一点就报警。
        更糟的是标准差会被离群点本身污染：真有 3 个离群时，
        std 被拉大，阈值跟着放宽，反而抓不到。
        MAD（中位数绝对偏差）以中位数为基准，离群点不参与计算，
        这才是找离群该用的统计量。

    为什么还要绝对下限：
        如果一整组图都很差（avg_sim 全在 0.5 附近），
        相对判断会挑出「最差的那个」，但实际每一个都不能用。
        加一个绝对下限，低于它才算问题——这是防「在垃圾里选相对好的」。

    Args:
        vectors:        [[float, ...], ...] 或 {label: [float, ...]}
        labels:         与 vectors 对应的标签（可选）
        sigma:          MAD 倍数。2.5 是找离群的常用保守取值
        min_group:      样本少于这个数就不判（3 个以下没法判断谁是异类）
        absolute_floor: 平均相似度低于此值才可能是离群（None = 不启用）

    Returns:
        {
          "outliers": [{"index", "label", "avg_sim", "z", "reason"}],
          "stats": {"n", "median", "mad", "threshold", "floor"},
          "pairs": [[i, j, sim], ...]
        }
    """
    # 统一成 (labels, vectors) 形式
    if isinstance(vectors, dict):
        labs = list(vectors.keys())
        vecs = list(vectors.values())
    else:
        vecs = list(vectors or [])
        labs = list(labels) if labels else [str(i) for i in range(len(vecs))]

    n = len(vecs)
    if n < min_group:
        return {
            "outliers": [],
            "stats": {"n": n, "median": 0.0, "mad": 0.0},
            "note": f"样本少于 {min_group} 个，不做离群判断",
        }

    # 两两相似度 → 每张图对其他的平均相似度
    avg_sims = []
    pairs = []
    for i in range(n):
        sims = []
        for j in range(n):
            if i == j:
                continue
            s = _cosine(vecs[i], vecs[j])
            sims.append(s)
            if j > i:
                pairs.append([i, j, round(s, 4)])
        avg_sims.append(sum(sims) / len(sims) if sims else 0.0)

    # ---- 中位数 + MAD ----
    ordered = sorted(avg_sims)
    if n % 2 == 1:
        median = ordered[n // 2]
    else:
        median = (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0

    deviations = sorted(abs(s - median) for s in avg_sims)
    if n % 2 == 1:
        mad = deviations[n // 2]
    else:
        mad = (deviations[n // 2 - 1] + deviations[n // 2]) / 2.0

    # MAD 为 0（大部分值完全相同）时退回一个极小的下限，
    # 否则阈值等于中位数本身，任何低于中位数的都会被判离群
    scale = mad if mad > 1e-6 else 1e-3
    threshold = median - float(sigma) * scale

    outliers = []
    for i, s in enumerate(avg_sims):
        # 条件一：相对异常（低于 median - sigma × MAD）
        rel_bad = s < threshold
        # 条件二：绝对下限（防止「在垃圾里挑相对好的」）
        abs_bad = (absolute_floor is None or s < float(absolute_floor))

        if not (rel_bad and abs_bad):
            continue

        if rel_bad and not abs_bad:
            reason = "相对偏低但仍在可接受范围"
        elif abs_bad and not rel_bad:
            reason = "低于绝对下限"
        else:
            reason = "相对与绝对都偏低"

        outliers.append({
            "index": i,
            "label": labs[i],
            "avg_sim": round(s, 4),
            "z": round((s - median) / scale, 2),
            "reason": reason,
        })

    # 最不像的排前面
    outliers.sort(key=lambda x: x["avg_sim"])

    return {
        "outliers": outliers,
        "stats": {
            "n": n,
            "median": round(median, 4),
            "mad": round(mad, 4),
            "threshold": round(threshold, 4),
            "floor": absolute_floor,
            "sigma": sigma,
        },
        "pairs": pairs,
    }


class ClusterAuditor:
    """按角色攒图、批量找离群。

    用法（一集出完图后）：
        au = ClusterAuditor(chapter_dir)
        au.add("林越", "/path/shot_03.png")
        au.add("林越", "/path/shot_07.png")
        ...
        report = au.audit()
    """

    def __init__(self, chapter_dir, vectorize=None):
        self.base = Path(chapter_dir)
        self.base.mkdir(parents=True, exist_ok=True)
        self.groups = {}        # 角色 → [(shot, path), ...]
        # 允许注入自定义向量化函数（默认用视觉记忆里的 CLIP）
        self._vectorize = vectorize
        self._cache = {}

    def add(self, character, image_path, shot=0):
        c = str(character or "").strip()
        if not c:
            return
        p = Path(image_path)
        if not p.exists():
            return
        self.groups.setdefault(c, []).append((int(shot or 0), p))

    def _vec(self, path):
        key = str(path)
        if key in self._cache:
            return self._cache[key]
        if self._vectorize is not None:
            v = self._vectorize(path)
        else:
            from .visual_memory import image_vector
            v = image_vector(path)
        self._cache[key] = v
        return v

    def audit(self, sigma=2.5, min_group=3, absolute_floor=0.75):
        """对每个角色的图组做离群检测。

        Args:
            sigma:          MAD 倍数，2.5 是找离群的常用保守取值
            min_group:      少于几个镜头就不判
            absolute_floor: 平均相似度低于此值才可能是离群

        Returns:
            {"characters": {角色: {"outliers": [...], "stats": {...}}},
             "total_outliers": int}
        """
        report = {"characters": {}, "total_outliers": 0}

        for name, items in self.groups.items():
            if len(items) < min_group:
                report["characters"][name] = {
                    "outliers": [],
                    "stats": {"n": len(items)},
                    "note": f"镜头数不足 {min_group}，跳过",
                }
                continue

            vecs = []
            labels = []
            for shot, p in items:
                v = self._vec(p)
                if not v:
                    continue
                vecs.append(v)
                labels.append(f"镜{shot:02d}" if shot else p.name)

            if len(vecs) < min_group:
                report["characters"][name] = {
                    "outliers": [],
                    "stats": {"n": len(vecs)},
                    "note": f"可向量化的镜头不足 {min_group}",
                }
                continue

            res = find_outliers(vecs, labels=labels, sigma=sigma,
                                min_group=min_group,
                                absolute_floor=absolute_floor)

            # 整组质量判断：离群检测只能挑出「相对差的」，
            # 但如果整组都不合格（median 低于下限），
            # 那不是「有一镜画错了」，是「这一批全得重来」——
            # 两种问题要分开报，处理方式完全不同。
            med = (res.get("stats") or {}).get("median") or 0.0
            if absolute_floor is not None and med < float(absolute_floor):
                res["group_quality"] = "POOR"
                res["group_note"] = (
                    f"整组中位数 {med:.3f} 低于下限 {float(absolute_floor):.3f}：这一批整体不可信，建议先查一致性方案（定妆照/参考图）而不是逐镜重做")
            else:
                res["group_quality"] = "OK"

            report["characters"][name] = res
            report["total_outliers"] += len(res.get("outliers") or [])
            if res.get("group_quality") == "POOR":
                report["poor_groups"] = report.get("poor_groups", 0) + 1

        return report

    def write_report(self, report=None, name="cluster_audit.json"):
        """把审计结果落盘。"""
        if report is None:
            report = self.audit()
        out = self.base / name
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        return out

    def summary_text(self, report=None):
        """给人工看的摘要。"""
        if report is None:
            report = self.audit()

        lines = []
        if not report.get("characters"):
            return "没有可审计的角色"

        for name, res in report["characters"].items():
            st = res.get("stats") or {}
            head = f'{name}：{st.get("n", 0)} 镜，中位数 {st.get("median", 0):.3f}，MAD {st.get("mad", 0):.3f}'
            lines.append(head)
            if res.get("note"):
                lines.append(f'  跳过：{res["note"]}')
                continue
            for o in res.get("outliers") or []:
                lines.append(f'  ⚠ {o["label"]} 偏离（平均相似度 {o["avg_sim"]:.3f}，z={o["z"]:.1f}，{o.get("reason", "")}）')
            if res.get("group_quality") == "POOR":
                lines.append(f'  ✗ 整组质量不合格：{res.get("group_note")}')
            elif not res.get("outliers"):
                lines.append("  ✓ 无明显离群")

        lines.append("")
        lines.append(f'合计 {report.get("total_outliers", 0)} 个疑似离群镜头')
        if report.get("poor_groups"):
            lines.append(f'另有 {report["poor_groups"]} 个角色整组质量不合格')
        return "\n".join(lines)
