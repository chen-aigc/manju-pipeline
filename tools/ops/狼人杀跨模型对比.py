#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""跨模型狼人杀：6 个座位分别用不同模型（或不同档位），量化各家表现。

为什么做这个：
    同一套规则、同一份提示词、同样的信息隔离条件下，让不同模型坐在同一桌上，
    能回答一个真实问题：**「换模型到底差在哪」**——是投票命中、带节奏、还是
    活不过两晚。这比跑 benchmark 更接近「模型在博弈里被用上」的样子。

用法：
    # 先看哪些模型能调通（火山方舟需在控制台开通；DeepSeek 官方用 LLM_API_KEY）
    python tools\\ops\\狼人杀跨模型对比.py --check --models "deepseek:deepseek-flash,ark:doubao-seed-2-1-pro-260915"

    # 正式跑：每局轮换座位，避免「强模型总拿狼」
    python tools\\ops\\狼人杀跨模型对比.py --games 6 --concurrency 2 ^
        --models "deepseek:deepseek-flash,deepseek:deepseek-v4-pro" ^
        --out logs/game_cross_models.json

输出的统计口径：
    · 每模型：场次 / 阵营胜负 / 平均调用与 token / 平均存活天数
    · 无效局（模型全挂、无胜方）自动跳过、不参与统计，退出码 2
    · 好人投票命中率（投到真狼）/ 狼刀命中神职率 / 查杀跟票率（复用记忆指标解析）
"""
import argparse
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from manju.core.game.cli import build_config, parse_model_specs, run_one  # noqa: E402


def _load_metrics_parser():
    """复用「狼人杀记忆指标」里的 parse_game（同一套正则，避免两处口径不一致）。"""
    path = ROOT / "tools" / "ops" / "狼人杀记忆指标.py"
    spec = importlib.util.spec_from_file_location("ww_metrics", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_models(specs):
    """逐个 ping 一下模型，返回 (ok, fail)；不跑对局，只花几个 token。"""
    from manju import llm

    out = []
    for s in specs:
        try:
            llm.chat([{"role": "user", "content": "只回复 OK"}], max_tokens=8,
                     json_mode=False, model=s.get("model"),
                     base_url=s.get("base_url"), api_key=s.get("api_key"))
            out.append((s["tag"], True, ""))
        except Exception as exc:  # noqa: BLE001
            out.append((s["tag"], False, str(exc)[:120]))
    return out


def run_games(config, models, games, concurrency, seed_base, quiet=True):
    """并发跑对局；每局轮换模型顺序（座位轮换），结果按 seed 排序。"""
    n = len(models)
    results = []

    def one(i):
        game_models = models[i % n:] + models[:i % n]
        seed = seed_base + i
        r = run_one(config, seed, verbose=not quiet, models=game_models)
        r["_index"] = i
        return r

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futs = [pool.submit(one, i) for i in range(games)]
        for fut in as_completed(futs):
            try:
                r = fut.result()
                results.append(r)
                print("  第 %2d 局完成：%s（%s 天，%s 调用，%s tokens，%ss）" % (
                    r["_index"] + 1, r["winner"], r["days"], r["calls"],
                    r["tokens"], r["elapsed"]), flush=True)
            except Exception as exc:  # noqa: BLE001
                print("  ⚠️ 一局失败：%s" % str(exc)[:160], flush=True)
    results.sort(key=lambda x: x["_index"])
    return results


def summarize(games, metrics):
    """按模型汇总：胜率、阵营、调用、token、投票命中、狼刀命中。"""
    agg = defaultdict(lambda: {
        "games": 0, "wins": 0, "wolf_games": 0, "wolf_wins": 0,
        "good_games": 0, "good_wins": 0, "calls": 0, "tokens": 0,
        "votes_good": 0, "votes_good_hit": 0,
        "wolf_kills": 0, "wolf_kills_god": 0,
        "roles": Counter(), "survived_days": [],
    })
    for g in games:
        ev = metrics.parse_game(g)
        roles = g.get("roles") or {}
        winners = {p for p, r in roles.items()
                   if (g["winner"] == "狼人阵营" and r == "狼人")
                   or (g["winner"] == "好人阵营" and r != "狼人")}
        models = g.get("models") or {}
        stats = g.get("player_stats") or {}
        for pname, model in models.items():
            a = agg[model]
            a["games"] += 1
            a["roles"][roles.get(pname, "?")] += 1
            if pname in winners:
                a["wins"] += 1
            if roles.get(pname) == "狼人":
                a["wolf_games"] += 1
                if pname in winners:
                    a["wolf_wins"] += 1
            else:
                a["good_games"] += 1
                if pname in winners:
                    a["good_wins"] += 1
            ps = stats.get(pname) or {}
            a["calls"] += int(ps.get("calls") or 0)
            a["tokens"] += int(ps.get("tokens") or 0)
        wolves = ev["wolves"]
        for day, voter, target in ev["votes"]:
            if voter in wolves:
                continue
            model = models.get(voter)
            if not model:
                continue
            agg[model]["votes_good"] += 1
            if target in wolves:
                agg[model]["votes_good_hit"] += 1
        for night, target in ev["wolf_kills"]:
            # 狼刀按「当晚还活着的狼」归属：简化成所有狼共同承担一次
            for p, r in roles.items():
                if r == "狼人":
                    model = models.get(p)
                    if model:
                        agg[model]["wolf_kills"] += 1
                        if target in ev["gods"]:
                            agg[model]["wolf_kills_god"] += 1
    return agg


def print_report(agg, games):
    n = len(games)
    print("\n" + "=" * 78)
    print("  跨模型狼人杀汇总（%d 局，每局轮换座位）" % n)
    print("=" * 78)
    print("  %-34s %4s %6s %7s %7s %8s %9s" % (
        "模型", "场次", "胜率", "狼胜率", "好人胜率", "票命中", "均tokens"))
    for model, a in sorted(agg.items(), key=lambda kv: -kv[1]["wins"] / max(1, kv[1]["games"])):
        wr = a["wins"] / max(1, a["games"]) * 100
        wwr = a["wolf_wins"] / max(1, a["wolf_games"]) * 100 if a["wolf_games"] else 0
        gwr = a["good_wins"] / max(1, a["good_games"]) * 100 if a["good_games"] else 0
        vh = a["votes_good_hit"] / max(1, a["votes_good"]) * 100
        print("  %-34s %4d %5.0f%% %6.0f%% %7.0f%% %7.1f%% %9d" % (
            model, a["games"], wr, wwr, gwr, vh, a["tokens"] // max(1, a["games"])))
    print("\n  备注：样本小（每模型每局一个座位），胜率波动大；看趋势不要当排名。")
    print("  投票命中 = 好人票里投到真狼的比例；6 人局随机基线约 33%。")


def main(argv=None):
    ap = argparse.ArgumentParser(description="跨模型狼人杀")
    ap.add_argument("--models", required=True,
                    help="逗号分隔 provider:model；ark=火山方舟，deepseek=DeepSeek 官方，省略=全局配置")
    ap.add_argument("--games", type=int, default=6)
    ap.add_argument("--players", type=int, default=6)
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--seed", type=int, default=7000)
    ap.add_argument("--out", default="logs/game_cross_models.json")
    ap.add_argument("--check", action="store_true", help="只检查模型能否调通，不跑对局")
    ap.add_argument("--resume", action="store_true",
                    help="从 --out 读取已有结果，补跑到 --games 局")
    args = ap.parse_args(argv)

    specs = parse_model_specs(args.models)
    if not specs:
        print("  ❌ --models 为空")
        return 1
    print("  模型（按座位循环）：")
    for i, s in enumerate(specs):
        print("   %d) %s" % (i + 1, s["tag"]))

    if args.check:
        bad = 0
        for tag, ok, err in check_models(specs):
            print("  %s %-40s %s" % ("✅" if ok else "❌", tag, err))
            bad += 0 if ok else 1
        print("\n  %d/%d 可用" % (len(specs) - bad, len(specs)))
        return 0 if bad == 0 else 1

    config = build_config(args.players)
    out = Path(args.out)
    games = []
    if args.resume and out.exists():
        games = json.loads(out.read_text(encoding="utf-8"))
        print("  续跑：已有 %d 局" % len(games))
    need = max(0, args.games - len(games))
    if need:
        new = run_games(config, specs, need, args.concurrency, args.seed + len(games))
        games += new
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(games, ensure_ascii=False, indent=2), encoding="utf-8")
        print("  已保存：%s（%d 局）" % (out, len(games)))

    valid = [g for g in games if g.get("winner") in ("狼人阵营", "好人阵营")]
    bad = [g for g in games if g.get("winner") not in ("狼人阵营", "好人阵营")]
    if bad:
        print("\n  ⚠️ 跳过 %d 局无效对局（模型不可用/额度耗尽，胜方为空）：" % len(bad))
        for g in bad:
            print("     seed=%s winner=%r aborted=%s" % (
                g.get("seed"), g.get("winner"), (g.get("aborted") or "")[:60]))
    metrics = _load_metrics_parser()
    agg = summarize(valid, metrics)
    print_report(agg, valid)
    return 0 if not bad else 2


if __name__ == "__main__":
    sys.exit(main())
