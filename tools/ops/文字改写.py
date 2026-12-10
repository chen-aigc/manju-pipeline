# -*- coding: utf-8 -*-
"""文字改写（T2）：图生图 + 指令，让模型在「原图」上重写那句台词，再过 OCR 门禁。

为什么不是「程序合成」（T3）：
    字体合成 100% 正确，但近距离一眼看出不像人手写（同一字每次一样、笔画均匀）。
    近景/剧情关键台词必须让模型来写 —— 它有笔压、连笔、纸面融合，天然像人。
    代价是字可能写错，所以用 OCR 门禁：不对就重抽，直到对为止。

三级方案里的位置：
    T1 抽卡（纯文生图）→ 像人但字错率高
    T2 图生图改写（本脚本）→ 像人 + 保留原图光照/纸面，字错率靠门禁压下去
    T3 程序合成（文字道具合成.py）→ 100% 正确，兜底

用法：
    python tools\\ops\\文字改写.py --image 写实_03_纸条.png --text 明天老地方见
    python tools\\ops\\文字改写.py --image x.png --text "小心台阶" --tries 6 --provider doubao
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
sys.path.insert(0, str(ROOT / "tools" / "ops"))

from 文字校验重抽 import check_text  # noqa: E402

# 指令模板：强调「只改文字、其余保持不变」，否则模型会把整张图重画
PROMPT_TMPL = (
    "把这张图片里纸张上的手写文字替换为：「{text}」。\n"
    "要求：保持原来的纸张材质、褶皱、光照、拍摄角度和笔迹风格不变，"
    "只改文字内容；文字要像真人手写，笔画自然、有轻重变化；"
    "除了纸张上的文字，其他任何元素都不要改变。"
)


def rewrite_once(image, text, out_path, provider="doubao", size=None, seed=-1):
    """调一次图生图，返回输出路径。"""
    from manju.plugins import registry

    inst = registry.make("image", provider, config={"out_path": str(out_path)})
    prompt = PROMPT_TMPL.format(text=text)
    res = inst.generate(prompt, "", seed=seed, size=size, ref_image=str(image))
    return Path(getattr(res, "path", out_path))


def rewrite_with_gate(image, text, out_dir="logs/text_rewrite", provider="doubao",
                      tries=4, size=None, seed=-1):
    """图生图改写 + OCR 门禁：不对就重抽。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    records = []
    started = time.time()
    for i in range(1, tries + 1):
        target = out / ("rewrite%02d.png" % i)
        try:
            path = rewrite_once(image, text, target, provider, size,
                                seed if seed >= 0 else -1)
        except Exception as exc:  # noqa: BLE001
            records.append({"try": i, "ok": False, "error": str(exc)[:200]})
            print("  第 %d 次：❌ 调用失败：%s" % (i, str(exc)[:120]), flush=True)
            continue
        rec = check_text(path, text)
        rec["try"] = i
        records.append(rec)
        print("  第 %d 次：%s ｜ 识别到 %r（置信度 %.2f）"
              % (i, "✅ 通过" if rec["ok"] else "❌ 不通过",
                 rec["recognized"][:40], rec["score"]), flush=True)
        if rec["ok"]:
            break
    ok = any(r.get("ok") for r in records)
    summary = {
        "ok": ok, "text": text, "image": str(image),
        "tries": len(records), "elapsed": round(time.time() - started, 1),
        "records": records, "ts": datetime.now().isoformat(timespec="seconds"),
    }
    with (out / "rewrite_log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, ensure_ascii=False) + "\n")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description="图生图改写文字 + OCR 门禁")
    ap.add_argument("--image", required=True, help="原图（已有手写字的图）")
    ap.add_argument("--text", required=True, help="新的台词")
    ap.add_argument("--provider", default="doubao")
    ap.add_argument("--tries", type=int, default=4)
    ap.add_argument("--size", default="", help="输出尺寸，如 1080x1920；留空随图")
    ap.add_argument("--seed", type=int, default=-1)
    ap.add_argument("--out-dir", default="logs/text_rewrite")
    args = ap.parse_args(argv)

    s = rewrite_with_gate(args.image, args.text, args.out_dir, args.provider,
                          args.tries, args.size or None, args.seed)
    print("\n  结论：%s（%d 次，%.1f 秒）"
          % ("✅ 拿到正确且像人写的文字" if s["ok"] else "❌ 全部失败，建议走 T3 合成兜底",
             s["tries"], s["elapsed"]))
    return 0 if s["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
