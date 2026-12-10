# -*- coding: utf-8 -*-
"""文字校验 + 重抽：生成图里的字对不对，用 OCR 自动判，不对就重抽。

为什么要这个：
    短剧/漫剧里「文字道具」（便签、门牌、手机屏、合同）是剧情信息载体，
    模型写错一个字，这条镜头就废；靠人眼一张张检查，量上来就崩。
    这里把「OCR 校验 → 不对就重抽」做成自动流程，让文字类镜头可量产。

设计取舍：
    · OCR 用 rapidocr（离线、中文强、无需 token）；只做「是否包含期望文字」的判定，
      不做版式/字体美观评分 —— 那是视觉审核的活。
    · 判定用「归一化后互相包含」而不是完全相等：OCR 可能多识别到纸张上的其他字。
    · 重抽走插件体系（registry.make('image', ...)），换供应商不用改这个脚本。

用法：
    # 只校验已有图
    python tools\\ops\\文字校验重抽.py --image output/风格剧情测试/写实_03_纸条.png --expect 你笑起来很好看

    # 生成 + 校验 + 不对自动重抽（最多 4 次）
    python tools\\ops\\文字校验重抽.py --prompt "便利店柜台上的一张纸条，手写中文" ^
        --expect 你笑起来很好看 --provider doubao --max-tries 4 --out-dir logs/text_retry
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

# 归一化时去掉的标点（OCR 常把标点识别成别的字符，不该因此判失败）
_PUNCT = set("，。！？、；：\"'“”‘’《》（）()【】[]…—-.!?,;:~ \t\r\n")


def normalize(text: str) -> str:
    """去掉标点和空白，只比文字本身。"""
    return "".join(ch for ch in str(text or "") if ch not in _PUNCT)


_OCR = None


def ocr_text(path) -> tuple:
    """返回 (识别到的文字, 平均置信度)。懒加载 OCR 引擎（首次加载约 2 秒）。"""
    global _OCR
    if _OCR is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR = RapidOCR()
    res, _ = _OCR(str(path))
    if not res:
        return "", 0.0
    texts = [t for _, t, _ in res]
    scores = [float(s) for _, _, s in res]
    return "".join(texts), round(sum(scores) / len(scores), 3)


def check_text(image, expect) -> dict:
    """判断图片里是否包含期望文字。"""
    got, score = ocr_text(image)
    want = normalize(expect)
    have = normalize(got)
    # 允许 OCR 多识别到周边字（纸张上的其他文字），只要期望串被包含
    ok = bool(want) and (want in have or have in want or _similar(want, have))
    return {
        "ok": ok,
        "expect": expect,
        "recognized": got,
        "score": score,
        "image": str(image),
    }


def _similar(a: str, b: str) -> bool:
    """容忍 1 个字的 OCR 误差（长度差 1 以内且重叠度 ≥ 80%）。"""
    if not a or not b or abs(len(a) - len(b)) > 1:
        return False
    common = sum(1 for ch in a if ch in b)
    return common / max(len(a), len(b)) >= 0.8


def verify_with_retry(prompt, expect, provider="doubao", out_dir="logs/text_retry",
                      max_tries=4, size=None, seed=-1) -> dict:
    """生成 → 校验 → 不对重抽。返回轮次记录。"""
    from manju.plugins import registry

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    records = []
    started = time.time()
    for i in range(1, max_tries + 1):
        target = out / ("try%02d.png" % i)
        cfg = {"out_path": str(target)}
        inst = registry.make("image", provider, config=cfg)
        res = inst.generate(prompt, "", seed=(seed if seed >= 0 else -1), size=size)
        path = getattr(res, "path", target)
        rec = check_text(path, expect)
        rec["try"] = i
        records.append(rec)
        print("  第 %d 次：%s ｜ 识别到 %r（置信度 %.2f）"
              % (i, "✅ 通过" if rec["ok"] else "❌ 不通过",
                 rec["recognized"][:40], rec["score"]), flush=True)
        if rec["ok"]:
            break
    ok = any(r["ok"] for r in records)
    summary = {
        "ok": ok,
        "tries": len(records),
        "max_tries": max_tries,
        "elapsed": round(time.time() - started, 1),
        "records": records,
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    log = out / "verify_log.jsonl"
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, ensure_ascii=False) + "\n")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description="文字校验 + 重抽")
    ap.add_argument("--image", default="", help="只校验这张图")
    ap.add_argument("--expect", required=True, help="期望出现的文字")
    ap.add_argument("--prompt", default="", help="给了就走「生成+校验+重抽」流程")
    ap.add_argument("--provider", default="doubao", help="图片插件名（默认 doubao）")
    ap.add_argument("--max-tries", type=int, default=4)
    ap.add_argument("--size", default="", help="如 1080x1920")
    ap.add_argument("--seed", type=int, default=-1)
    ap.add_argument("--out-dir", default="logs/text_retry")
    args = ap.parse_args(argv)

    if args.prompt:
        size = args.size or None
        s = verify_with_retry(args.prompt, args.expect, args.provider, args.out_dir,
                              args.max_tries, size, args.seed)
        print("\n  结论：%s（%d 次尝试，%.1f 秒）"
              % ("✅ 拿到可用文字" if s["ok"] else "❌ 全部失败", s["tries"], s["elapsed"]))
        return 0 if s["ok"] else 1

    if not args.image:
        raise SystemExit("要么给 --image，要么给 --prompt")

    r = check_text(args.image, args.expect)
    print("  期望：%s" % r["expect"])
    print("  识别：%s（置信度 %.2f）" % (r["recognized"], r["score"]))
    print("  判定：%s" % ("✅ 通过" if r["ok"] else "❌ 不通过"))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
