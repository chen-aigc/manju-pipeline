# -*- coding: utf-8 -*-
"""把「依赖补齐 + 视觉/语义记忆可跑 + OpenAPI 快照」这三个事实写进文档。

验证到的事实（2026-12-08 01:20 实测）：
    语义检索   VectorMemory + bge-small-zh 正常，查询「黑伞人是谁」Top1=0.598 命中正确摘要
    人脸识别   InsightFace buffalo_s 已下载；faces_in() 返回 vec/bbox/area/det_score；
               定妆照可检出 4 张脸、水墨单镜可检出 1 张、阔景 0 张（不是 bug，是画面没脸）
    待标定     同一人/不同人的 cos 分布还没测 → face_memory 的判定阈值仍是经验值

写入：
    README.md              「视觉特征记忆」一段 + 已知局限 + 状态
    requirements-optional.txt   补 torch / sentence-transformers / insightface / onnxruntime
    docs/开发规范.md       §七 文档与数字：脚本列表补 openapi快照.py
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
README = ROOT / "README.md"
OPT = ROOT / "requirements-optional.txt"
SPEC = ROOT / "docs" / "开发规范.md"


def patch(path, old, new, label):
    t = path.read_text(encoding="utf-8")
    if old not in t:
        print("  ⚠️ 未匹配：%s" % label)
        return False
    path.write_text(t.replace(old, new, 1), encoding="utf-8")
    print("  ✅ %s" % label)
    return True


def main():
    # ---- README：视觉记忆状态 ----
    patch(README,
          "core/face_memory.py 已按 ArcFace 写好，模型尚未下载 —— 这一层目前不可用。",
          "core/face_memory.py 已按 ArcFace 写好；2026-12-08 补齐 insightface + onnxruntime 后\n"
          "buffalo_s 模型已下载、faces_in() 可用（定妆照检出 4 张脸、单镜 1 张、阔景 0 张）。\n"
          "**还没做的只剩「阈值标定」**：同一人/不同人的 cos 分布需要在一批真实样本上测，\n"
          "现在 face_memory 的判定阈值仍是经验值。",
          "README：视觉特征记忆状态更新")

    patch(README,
          "- **视觉向量层未完成**：CLIP 实测判不了身份（同一人 0.92 / 不同人 0.79），已改用 ArcFace 但模型仍在接入",
          "- **视觉向量层部分可用**：CLIP 实测判不了身份（同一人 0.92 / 不同人 0.79），已换 ArcFace（InsightFace buffalo_s，"
          "2026-12-08 依赖补齐、模型已下载、可检出人脸并返回向量）；**判定阈值尚未在真实样本上标定**",
          "README：已知局限更新")

    patch(README,
          "**进行中**：视觉特征记忆从 CLIP 换到 ArcFace；40 镜完整一集用新管线验证中。",
          "**进行中**：ArcFace 阈值标定（同一人/不同人的 cos 分布）；40 镜完整一集用新管线验证中。",
          "README：状态更新")

    # ---- requirements-optional：补视觉/语义依赖 ----
    t = OPT.read_text(encoding="utf-8")
    if "sentence-transformers" in t:
        print("  - requirements-optional 已有感知依赖")
    else:
        block = """
# ---- 语义检索 + 人脸身份（记忆系统的向量层）----
# 不装也能跑主流程：memory.recall() 会降级成「最近 N 条摘要」，
# 视觉一致性检测直接跳过——不会报错，只是少了这两层能力。
#
# 体积实测（2026-12-08，Windows / Python 3.12）：
#   torch (CPU)            约 1.1 GB（一定要用 CPU 索引，否则带 CUDA 超过 2.5 GB）
#   sentence-transformers  约 250 MB（含 transformers / tokenizers / scikit-learn）
#   insightface + onnxruntime + opencv  约 150 MB
#   模型：bge-small-zh-v1.5 约 100 MB；InsightFace buffalo_s 约 100 MB
#   国内建议：HF_ENDPOINT=https://hf-mirror.com
#
# 装法（CPU 版 torch 走官方 CPU 索引）：
#   pip install torch --index-url https://download.pytorch.org/whl/cpu
#   pip install sentence-transformers insightface onnxruntime
#
# 装完验证：
#   python tools/ops/感知层自检.py
sentence-transformers>=3.0
insightface>=0.7
onnxruntime>=1.16
"""
        OPT.write_text(t.rstrip("\n") + "\n" + block, encoding="utf-8")
        print("  ✅ requirements-optional：补感知层依赖（含体积与装法说明）")

    # ---- 开发规范：脚本列表补 openapi快照 ----
    patch(SPEC,
          "`tools/ops/核实文档数字.py`、`tools/ops/修正文档数字.py`、`tools/ops/重构进度核查.py`",
          "`tools/ops/核实文档数字.py`、`tools/ops/修正文档数字.py`、`tools/ops/重构进度核查.py`、"
          "`tools/ops/openapi快照.py`（接口增删改对比：改路由后跑一次，有变化会列出并提醒同步文档）",
          "开发规范：文档与数字补 openapi快照.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
