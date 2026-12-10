# -*- coding: utf-8 -*-
"""狼人杀多局结果统计：胜率 / 天数 / 调用量 / 成本估算 + 简单的「信息可信度」指标。

为什么单独写：
    cli 只打印「各阵营几胜」；要看样本量够不够、成本多少、预言家/女巫这类
    信息位有没有被认出来，需要从 JSON 里再算一遍。顺手算 token 成本的量级。

用法：
    python tools/ops/狼人杀统计.py logs/game_6p_40.json
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

# DeepSeek 常见价位区间（元 / 百万 tokens），只做量级估算
PRICE_IN = 2.0
PRICE_OUT = 8.0


def main(argv):
    path = Path(argv[1] if len(argv) > 1 else "logs/game_6p_40.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    n = len(data)
    print("  局数:", n, " 文件:", path)

    winners = Counter(r["winner"] for r in data)
    print("\n  ── 胜负分布 ──")
    for k, v in winners.most_common():
        print("   %-8s %2d 局  %5.1f%%" % (k, v, v / n * 100))

    days = [r["days"] for r in data]
    calls = [r["calls"] for r in data]
    toks = [r["tokens"] for r in data]
    secs = [r["elapsed"] for r in data]
    print("\n  ── 对局规模 ──")
    print("   天数   平均 %.1f（min %d / max %d）" % (sum(days) / n, min(days), max(days)))
    print("   调用   平均 %.1f 次（合计 %d）" % (sum(calls) / n, sum(calls)))
    print("   tokens 平均 %.0f（合计 %d）" % (sum(toks) / n, sum(toks)))
    print("   耗时   平均 %.1f 秒（合计 %.1f 分钟）" % (sum(secs) / n, sum(secs) / 60))

    total_tok = sum(toks)
    cost = total_tok / 1e6 * (PRICE_IN * 0.7 + PRICE_OUT * 0.3)
    print("\n  ── 成本估算 ──")
    print("   合计 %.2f 万 tokens；按 输入 ¥%.1f/M、输出 ¥%.1f/M、7:3 估，约 ¥%.2f"
          % (total_tok / 10000, PRICE_IN, PRICE_OUT, cost))
    print("   单局约 ¥%.3f" % (cost / n))

    # 狼人胜率：6 人局 2 狼，狼赢=狼人阵营
    wolf = winners.get("狼人阵营", 0)
    good = n - wolf
    print("\n  ── 阵营胜率 ──")
    print("   狼人 %d 局（%.0f%%） / 好人 %d 局（%.0f%%)"
          % (wolf, wolf / n * 100, good, good / n * 100))
    # 二项分布 95% 置信区间（近似正态）
    p = wolf / n
    se = (p * (1 - p) / n) ** 0.5
    print("   狼胜率 95%% 区间：%.0f%% ~ %.0f%%（样本 %d 局）"
          % (max(0, (p - 1.96 * se) * 100), min(100, (p + 1.96 * se) * 100), n))

    # 每局角色分布（确认配置一致）
    cfg = Counter(tuple(sorted(Counter(r["roles"].values()).items())) for r in data)
    print("\n  ── 角色配置分布 ──")
    for k, v in cfg.most_common():
        print("   %s × %d 局" % (dict(k), v))

    # 历史长度：反映「发言/记忆」规模
    lens = [len(r.get("history") or []) for r in data]
    print("\n  ── 记忆规模 ──")
    print("   每局历史条数 平均 %.0f（min %d / max %d）" % (sum(lens) / n, min(lens), max(lens)))
    if data and data[0].get("history"):
        print("   历史样例：")
        for row in data[0]["history"][:3]:
            print("    ", str(row)[:140])


if __name__ == "__main__":
    main(sys.argv)
