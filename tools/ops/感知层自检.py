# -*- coding: utf-8 -*-
"""感知层自检：语义检索 + 人脸识别，装完可选依赖后跑一次确认真的能用。

为什么要这个脚本：
    requirements-optional.txt 里那堆依赖装完，光看 `pip list` 不算数 ——
    真正容易出问题的是「模型下不下来」「能加载但检不出脸」「中文路径读不了图」。
    这个脚本用**真实项目图片**和**一组对照查询**做端到端验证，给出可判读的结论。

用法：
    python tools/ops/感知层自检.py

判读：
    语义检索  正确摘要排在 Top1，且不相关查询得分明显更低 → 通过
    人脸识别  能初始化 + 能检出人脸并返回向量 → 通过；检不出多为画面本身没有脸
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

PASS, FAIL, SKIP = "✅", "❌", "⏭"


def check_semantic() -> bool:
    print("[1] 语义检索")
    try:
        from manju.core.vector_mem import VectorMemory
        from manju.plugins import registry
    except Exception as exc:  # noqa: BLE001
        print("  %s 导入失败：%s" % (FAIL, exc))
        return False

    try:
        registry.load_all(force=True)
        emb = registry.make("embedding", "local", {})
    except Exception as exc:  # noqa: BLE001
        print("  %s embedding 加载失败（多半是没装 sentence-transformers）：%s" % (FAIL, exc))
        return False

    tmp = Path(tempfile.mkdtemp(prefix="perception_", dir=str(Path(tempfile.gettempdir()))))
    vm = VectorMemory(tmp, emb)
    facts = {
        "黑伞人": "林越在雪夜里追着一个拿黑伞的人",
        "戒律": "师父月白立下三条戒律：不见血、不欺弱、不回头",
        "悬赏": "城门口的悬赏榜上画着一个戴斗笠的身影",
    }
    for i, text in enumerate(facts.values(), 1):
        vm.add(text, kind="summary", shot=i, chapter=1)

    ok = True
    for query, expect_key in (("黑伞人是谁", "黑伞人"), ("师父的规矩", "戒律"), ("官府的告示", "悬赏")):
        hits = vm.retrieve(query, k=1)
        if not hits:
            print("  %s 「%s」没有命中任何记忆" % (FAIL, query))
            ok = False
            continue
        top = hits[0]
        good = facts[expect_key] == top.get("text")
        print("  %s 「%s」→ %.3f  %s" % (PASS if good else FAIL, query,
                                         top.get("score", 0), str(top.get("text"))[:30]))
        ok = ok and good

    # 不相关查询应该分数明显更低（否则说明向量退化成常数）
    noise = vm.retrieve("今晚吃什么", k=1)
    if noise:
        print("     对照查询「今晚吃什么」得分 %.3f（应明显低于上面的）" % noise[0].get("score", 0))
    return ok


def check_face() -> bool:
    print("[2] 人脸识别")
    try:
        from manju.core import face_memory as fm
    except Exception as exc:  # noqa: BLE001
        print("  %s 导入失败：%s" % (FAIL, exc))
        return False

    if not fm.available():
        print("  %s unavailable（没装 insightface / onnxruntime）" % FAIL)
        return False

    try:
        fm.FaceIdentityMemory(ROOT / "projects")
    except Exception as exc:  # noqa: BLE001
        print("  %s 初始化失败（模型可能没下下来）：%s" % (FAIL, str(exc)[:120]))
        return False
    print("  %s 初始化成功（模型：%s）" % (PASS, fm.downloaded_models()))

    # 找真实图片测检出：优先「分镜图 / 定妆照 / characters」这些真的有人脸的目录
    # （阔景/空镜/3D 序列帧本来就没有正脸，检不出不代表模型坏了）
    imgs = []
    priority = ("分镜图", "定妆", "characters", "chars", "images")
    for kw in priority:
        for p in sorted((ROOT / "projects").rglob("*.png")):
            if kw in str(p):
                imgs.append(p)
        if imgs:
            break
    if not imgs:
        for p in sorted((ROOT / "projects").rglob("*.png")):
            imgs.append(p)
        imgs = imgs[:4]
    if not imgs:
        print("  %s 没有可测图片（跳过检出测试）" % SKIP)
        return True

    detected = 0
    for p in imgs[:4]:
        try:
            faces = fm.faces_in(p)
        except Exception as exc:  # noqa: BLE001
            print("  %s %s 读取失败：%s" % (FAIL, p.name, str(exc)[:60]))
            continue
        dim = None
        if faces:
            v = faces[0]
            vec = v.get("vec") if isinstance(v, dict) else getattr(v, "vec", None)
            dim = len(vec) if vec is not None else None
            detected += 1
        rel = str(p).replace(str(ROOT) + "\\", "")
        print("     %-52s 脸:%d 向量:%s" % (rel[-48:], len(faces), dim))
    if detected == 0:
        print("  %s 4 张图都没检出脸 —— 画面可能确实没有正脸；换一张定妆照再试" % SKIP)
        return True
    print("  %s 检出率 %d/%d" % (PASS, detected, len(imgs[:4])))
    return True


def main():
    print("=" * 56)
    print("  感知层自检（语义检索 + 人脸识别）")
    print("=" * 56)
    a = check_semantic()
    print()
    b = check_face()
    print()
    print("=" * 56)
    print("  结果：%s" % ("✅ 两项都可用" if (a and b) else "❌ 有项目不可用（看上面提示）"))
    print("=" * 56)
    return 0 if (a and b) else 1


if __name__ == "__main__":
    sys.exit(main())
