# -*- coding: utf-8 -*-
"""多 AI 博弈 · 命令行入口。

用法：
    # 跑一局（默认 6 人，1 局）
    python -m manju.core.game.cli

    # 跑 5 局，看不同随机种子的结果分布
    python -m manju.core.game.cli --games 5

    # 指定种子（可复现同一局）
    python -m manju.core.game.cli --seed 42

    # 12 人局
    python -m manju.core.game.cli --players 12

    # 只看结果不看过程
    python -m manju.core.game.cli --games 10 --quiet

    # 保存完整对局记录
    python -m manju.core.game.cli --out logs/game.json

设计取舍：
    默认只跑 1 局——每局约 15 局调用、15 秒，跑多了会刷屏且花钱。
    要统计胜率就显式加 --games N，数量由用户控制，不替用户花这个钱。
"""
import argparse
import json
import sys
import time
from pathlib import Path

from .engine import AIPlayer, GameRunner
from .rules import GameConfig


def build_config(n_players):
    """按人数分配角色。

    分配原则（狼人杀通用比例）：
        狼 : 好 ≈ 1 : 2
        好人里最重要的一神是预言家，6 人以上必给
        女巫在 6 人以上给，12 人以下给一个

    6 人  → 2 狼 2 民 1 预 1 女巫
    8 人  → 2 狼 4 民 1 预 1 女巫
    9 人  → 3 狼 3 民 1 预 1 女巫
    12 人 → 4 狼 5 民 1 预 1 女巫（简化版，不上猎人白痴）
    """
    n = int(n_players or 6)
    if n < 4:
        raise SystemExit("至少 4 个玩家")

    n_wolf = max(1, round(n / 3))
    n_seer = 1 if n >= 6 else 0
    n_witch = 1 if n >= 6 else 0
    n_villager = n - n_wolf - n_seer - n_witch
    if n_villager < 0:
        n_villager = 0
        n_wolf = max(1, n - n_seer - n_witch)

    return GameConfig(n_werewolf=n_wolf, n_villager=n_villager,
                      n_seer=n_seer, n_witch=n_witch)


def make_players(config, model_tag="", cache=None, traj=None):
    names = [f"玩家{i}" for i in range(1, config.total + 1)]
    return [AIPlayer(i, name, model_tag=model_tag, cache=cache, traj=traj)
            for i, name in enumerate(names, 1)]


def run_one(config, seed, verbose, cache_dir="", traj_dir=""):
    """跑一局。

    cache_dir 给定时，每局的决策结果按种子落盘（logs/cache/game_<seed>.jsonl）；
    用同一个种子 + 同一份缓存再跑一次 = 全缓存命中、零模型调用、完全复现。
    这是「agent runtime 幂等重放」的最小可运行版本。
    """
    from .runtime import ActionCache, Trajectory

    cache = ActionCache(Path(cache_dir) / f"game_{seed}.jsonl") if cache_dir else None
    traj = Trajectory(Path(traj_dir) / f"game_{seed}.jsonl") if traj_dir else None
    players = make_players(config, cache=cache, traj=traj)
    runner = GameRunner(players, config, seeder=seed, verbose=verbose)
    t0 = time.time()
    game = runner.run()
    hits = sum(p.cache_hits for p in players) if cache is not None else 0
    if cache is not None:
        cache.close()
    if traj is not None:
        traj.close()
    return {
        "seed": seed,
        "winner": game.winner.value if game.winner else "?",
        "days": game.day,
        "players": len(game.players),
        "calls": sum(p.call_count for p in players),
        "tokens": sum(p.total_tokens for p in players),
        "cache_hits": hits,
        "elapsed": round(time.time() - t0, 1),
        "roles": {p.name: p.role.value for p in game.players.values()},
        "history": getattr(runner, "log", []),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="python -m manju.core.game.cli",
        description="让多个 AI 打一局狼人杀")
    ap.add_argument("--players", type=int, default=6,
                    help="玩家人数（默认 6）")
    ap.add_argument("--games", type=int, default=1,
                    help="跑几局（默认 1）")
    ap.add_argument("--seed", type=int, default=None,
                    help="随机种子，指定后可复现同一局")
    ap.add_argument("--quiet", action="store_true",
                    help="只输出结果，不打印对局过程")
    ap.add_argument("--out", default="",
                    help="把完整记录写成 JSON 到这个路径")
    ap.add_argument("--cache-dir", default="",
                    help="动作缓存目录：同种子重跑会全命中缓存（零模型调用、可复现）")
    ap.add_argument("--traj-dir", default="",
                    help="轨迹日志目录：每次决策写一行 JSONL（agent trace 风格）")
    args = ap.parse_args(argv)

    config = build_config(args.players)

    print("=" * 60)
    print("多 AI 博弈 · 狼人杀")
    print(f"角色配置：{config.n_werewolf} 狼 / {config.n_villager} 民 / {config.n_seer} 预言家 / {config.n_witch} 女巫（共 {config.total} 人）")
    print("=" * 60)

    results = []
    for i in range(max(1, args.games)):
        seed = args.seed if args.seed is not None else (
            None if args.games > 1 else 42)
        if args.games > 1:
            print("\n########## 第 %d 局 ##########" % (i + 1))
        r = run_one(config, seed if seed is not None else (i + 100),
                    verbose=not args.quiet,
                    cache_dir=args.cache_dir, traj_dir=args.traj_dir)
        results.append(r)
        print(f'\n结果：{r["winner"]}（{r["days"]} 天，{r["calls"]} 次调用，{r["tokens"]} tokens，{r["elapsed"]:.1f} 秒）')

    # 多局时给个汇总
    if len(results) > 1:
        print("\n" + "=" * 60)
        print(f"汇总（{len(results)} 局）")
        print("=" * 60)
        from collections import Counter
        c = Counter(r["winner"] for r in results)
        for k, v in c.most_common():
            print(f"  {k:<10} {v} 局（{v / len(results) * 100:.0f}%）")
        print(f'  平均天数 {sum(r["days"] for r in results) / len(results):.1f}，平均调用 {sum(r["calls"] for r in results) / len(results):.0f} 次，平均 {sum(r["elapsed"] for r in results) / len(results):.1f} 秒')

    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(results, ensure_ascii=False, indent=2),
                     encoding="utf-8")
        print("\n完整记录已保存：%s" % p)

    return 0


if __name__ == "__main__":
    sys.exit(main())
