# -*- coding: utf-8 -*-
"""狼人杀批量对局：指定人数 / 局数 / 种子起点，跑完存 JSON。

为什么不用 `python -m manju.core.game.cli --games N`：
    cli 多局时的种子固定是 i+100，重跑会和已有样本撞种子（等于重复同样的局）；
    而且它一次只能跑一种人数配置。批量实验需要「可指定种子区间 + 分别落
    6 人局 / 12 人局两个文件」，所以这里自己循环。

用法：
    python tools/ops/狼人杀批量跑.py --players 6 --games 100 --seed-start 1000 --out logs/game_6p_100.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from manju.core.game.cli import build_config, make_players  # noqa: E402
from manju.core.game.engine import GameRunner  # noqa: E402


def run_one(config, seed):
    players = make_players(config)
    runner = GameRunner(players, config, seeder=seed, verbose=False)
    t0 = time.time()
    game = runner.run()
    return {
        "seed": seed,
        "winner": game.winner.value if game.winner else "?",
        "days": game.day,
        "players": len(game.players),
        "calls": sum(p.call_count for p in players),
        "tokens": sum(p.total_tokens for p in players),
        "elapsed": round(time.time() - t0, 1),
        "roles": {p.name: p.role.value for p in game.players.values()},
        "history": getattr(runner, "log", []),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", type=int, default=6)
    ap.add_argument("--games", type=int, default=5)
    ap.add_argument("--seed-start", type=int, default=1000)
    ap.add_argument("--out", default="logs/game_batch.json")
    args = ap.parse_args(argv)

    config = build_config(args.players)
    print("配置：%d 狼 / %d 民 / %d 预 / %d 女巫（共 %d 人），跑 %d 局"
          % (config.n_werewolf, config.n_villager, config.n_seer,
             config.n_witch, config.total, args.games), flush=True)

    results = []
    t_all = time.time()
    for i in range(args.games):
        seed = args.seed_start + i
        try:
            r = run_one(config, seed)
        except Exception as exc:  # noqa: BLE001
            print("  第 %d 局（seed=%d）失败：%s" % (i + 1, seed, str(exc)[:120]), flush=True)
            continue
        results.append(r)
        print("  [%d/%d] seed=%d → %s（%d 天 / %d 调用 / %d tokens / %.1fs）"
              % (i + 1, args.games, seed, r["winner"], r["days"], r["calls"],
                 r["tokens"], r["elapsed"]), flush=True)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    total_tok = sum(r["tokens"] for r in results)
    print("\n完成 %d 局，总 tokens %d，总耗时 %.1f 分钟"
          % (len(results), total_tok, (time.time() - t_all) / 60))
    print("结果已保存：%s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
