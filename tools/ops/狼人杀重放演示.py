# -*- coding: utf-8 -*-
"""演示「agent runtime 的幂等重放」：同一局跑两次，第二次零模型调用、结果一致。

这是整条思路的最小可验证版本：
    ① 每次决策（prompt → 模型返回）落盘成动作缓存
    ② 崩溃/重启后，用同一随机种子重跑：所有决策命中缓存，不花一分钱
    ③ 结果与第一次完全一致 → 说明「重放是确定性的」

对应企业级 agent runtime 里的 durable execution / 幂等 step；
这里用狼人杀演示，是因为它每一步都在调模型，最容易暴露「重放不一致」。

用法：
    python tools/ops/狼人杀重放演示.py --seed 7777
"""
import argparse
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from manju.core.game.cli import build_config, run_one  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7777)
    ap.add_argument("--players", type=int, default=6)
    ap.add_argument("--workdir", default="logs/replay_demo")
    args = ap.parse_args(argv)

    root = Path(args.workdir)
    if root.exists():
        shutil.rmtree(root)
    cache = root / "cache"
    config = build_config(args.players)

    print("  第 1 次：冷启动（每次决策都调模型）", flush=True)
    r1 = run_one(config, args.seed, verbose=False,
                 cache_dir=str(cache), traj_dir=str(root / "traj_run1"))

    print("  第 2 次：同种子重放（应全部命中缓存）", flush=True)
    r2 = run_one(config, args.seed, verbose=False,
                 cache_dir=str(cache), traj_dir=str(root / "traj_run2"))

    cache_file = cache / ("game_%d.jsonl" % args.seed)
    rows = sum(1 for _ in cache_file.open(encoding="utf-8")) if cache_file.exists() else 0

    print("\n  ── 对比 ──")
    fmt = "  %-14s %-18s %-18s"
    print(fmt % ("指标", "第 1 次（冷启动）", "第 2 次（重放）"))
    for label, k in (("模型调用", "calls"), ("tokens", "tokens"),
                     ("耗时(秒)", "elapsed"), ("缓存命中", "cache_hits")):
        print(fmt % (label, r1.get(k), r2.get(k)))
    print(fmt % ("胜方", r1["winner"], r2["winner"]))
    print(fmt % ("天数", r1["days"], r2["days"]))

    ok = (r2["calls"] == 0 and r1["winner"] == r2["winner"]
          and r1["days"] == r2["days"] and r1["history"] == r2["history"])
    print("\n  缓存条数：%d" % rows)
    print("  结论：%s" % ("✅ 重放完全一致，零模型调用" if ok
                         else "❌ 重放不一致，需要检查确定性"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
