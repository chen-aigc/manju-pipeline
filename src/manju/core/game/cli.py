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


def parse_model_specs(spec):
    """解析 --models：逗号分隔的 provider:model（裸 model 则用全局配置）。

    provider 映射：
        ark       火山方舟（ARK_BASE_URL + ARK_API_KEY）——豆包 / DeepSeek / GLM / Kimi / Qwen 都有
        deepseek  DeepSeek 官方（LLM_BASE_URL + LLM_API_KEY）
        mimo      Xiaomi MiMo 官方（MIMO_BASE_URL + MIMO_API_KEY）
        kimi      Moonshot 官方（MOONSHOT_BASE_URL + MOONSHOT_API_KEY）
        glm       智谱官方（GLM_BASE_URL + GLM_API_KEY）
        qwen      阿里云百炼通义（DASHSCOPE_BASE_URL + DASHSCOPE_API_KEY）
        bailian   阿里云百炼上托管的其它家模型（如 glm-5.3，同一把 DASHSCOPE key）
        minimax   MiniMax 官方（MINIMAX_BASE_URL + MINIMAX_API_KEY）
        其他/省略  用全局配置的模型
    """
    from ... import config

    out = []
    for raw in (spec or "").split(","):
        item = raw.strip()
        if not item:
            continue
        if ":" in item:
            provider, model = item.split(":", 1)
        else:
            provider, model = "default", item
        provider = provider.lower()
        if provider == "ark":
            out.append({"model": model, "base_url": config.ARK_BASE_URL,
                        "api_key": config.ARK_API_KEY, "tag": "ark:" + model})
        elif provider == "deepseek":
            out.append({"model": model, "base_url": config.LLM_BASE_URL,
                        "api_key": config.LLM_API_KEY, "tag": "deepseek:" + model})
        elif provider == "mimo":
            out.append({"model": model, "base_url": config.MIMO_BASE_URL,
                        "api_key": config.MIMO_API_KEY, "tag": "mimo:" + model})
        elif provider == "kimi":
            out.append({"model": model, "base_url": config.MOONSHOT_BASE_URL,
                        "api_key": config.MOONSHOT_API_KEY, "tag": "kimi:" + model})
        elif provider == "glm":
            out.append({"model": model, "base_url": config.GLM_BASE_URL,
                        "api_key": config.GLM_API_KEY, "tag": "glm:" + model})
        elif provider == "qwen":
            out.append({"model": model, "base_url": config.DASHSCOPE_BASE_URL,
                        "api_key": config.DASHSCOPE_API_KEY, "tag": "qwen:" + model})
        elif provider == "minimax":
            out.append({"model": model, "base_url": config.MINIMAX_BASE_URL,
                        "api_key": config.MINIMAX_API_KEY, "tag": "minimax:" + model})
        elif provider == "bailian":
            # 阿里云百炼官方托管（GLM-5.3 等在百炼上的模型走这个；不是聚合转售）
            out.append({"model": model, "base_url": config.DASHSCOPE_BASE_URL,
                        "api_key": config.DASHSCOPE_API_KEY, "tag": "bailian:" + model})
        elif provider == "openai":
            out.append({"model": model,
                        "base_url": getattr(config, "OPENAI_BASE_URL", ""),
                        "api_key": getattr(config, "OPENAI_API_KEY", ""),
                        "tag": "openai:" + model})
        else:
            out.append({"model": None if model == "default" else model,
                        "base_url": None, "api_key": None, "tag": model})
    return out


def make_players(config, model_tag="", cache=None, traj=None, models=None):
    """创建玩家。

    models：可选，按座位顺序给每个玩家一份模型配置
        [{"model": "...", "base_url": "...", "api_key": "...", "tag": "..."}]
    不传 = 所有玩家用全局 config 的模型（旧行为）。
    """
    names = [f"玩家{i}" for i in range(1, config.total + 1)]
    out = []
    for i, name in enumerate(names, 1):
        m = models[(i - 1) % len(models)] if models else None
        if m:
            out.append(AIPlayer(i, name, model_tag=m.get("tag", m.get("model", "")),
                                cache=cache, traj=traj, model=m.get("model"),
                                base_url=m.get("base_url"), api_key=m.get("api_key")))
        else:
            out.append(AIPlayer(i, name, model_tag=model_tag, cache=cache, traj=traj))
    return out


def run_one(config, seed, verbose, cache_dir="", traj_dir="", models=None):
    """跑一局。

    cache_dir 给定时，每局的决策结果按种子落盘（logs/cache/game_<seed>.jsonl）；
    用同一个种子 + 同一份缓存再跑一次 = 全缓存命中、零模型调用、完全复现。
    这是「agent runtime 幂等重放」的最小可运行版本。
    """
    from .runtime import ActionCache, Trajectory

    cache = ActionCache(Path(cache_dir) / f"game_{seed}.jsonl") if cache_dir else None
    traj = Trajectory(Path(traj_dir) / f"game_{seed}.jsonl") if traj_dir else None
    players = make_players(config, cache=cache, traj=traj, models=models)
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
        "aborted": getattr(runner, "abort_reason", ""),
        "models": {p.name: p.model_tag for p in players},
        "player_stats": {p.name: {"model": p.model_tag, "calls": p.call_count,
                                  "tokens": p.total_tokens,
                                  "cache_hits": p.cache_hits,
                                  "errors": bool(p.last_error)}
                         for p in players},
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
    ap.add_argument("--models", default="",
                    help="跨模型对局：逗号分隔 provider:model（如 ark:doubao-seed-2-1-pro-260915,"
                         "ark:kimi-k3-1-pro-261024）；按座位循环分配，不传=全部用全局模型")
    args = ap.parse_args(argv)

    config = build_config(args.players)
    models = parse_model_specs(args.models)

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
        # 跨模型：每局把模型顺序循环一格，长期看各模型拿到的角色更均衡
        game_models = (models[i % len(models):] + models[:i % len(models)]) if models else None
        r = run_one(config, seed if seed is not None else (i + 100),
                    verbose=not args.quiet,
                    cache_dir=args.cache_dir, traj_dir=args.traj_dir,
                    models=game_models)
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
