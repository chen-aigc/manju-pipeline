# -*- coding: utf-8 -*-
"""狼人杀「记忆是否被用上」的逐轮指标（不是只看胜负）。

为什么需要这个：
    胜率只能说明「打得赢/打不赢」，说明不了 AI 有没有把前面听到的信息用上。
    这里从对局历史文本里挖三类可计算的行为指标：

    ① 好人投票命中率    好人投出去的票里，有多少落在真狼身上（对比随机基线）
    ② 预言家信息利用率  预言家报出「查杀」之后的那个白天，好人有没有跟着投他
    ③ 狼刀命中神职率    狼夜里刀的人里，有多少落到预言家/女巫（对比随机基线）

    另外统计「自称身份前后矛盾」的次数（同一个玩家在局内先说村民、后说预言家），
    作为记忆一致性的一阶近似。

数据来源：logs/game_*.json（对局记录由 game/cli.py 落盘，history 是纯文本行）

用法：
    python tools/ops/狼人杀记忆指标.py logs/game_6p_100.json logs/game_6p_40.json
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DAY_HDR = re.compile(r"── 第 (\d+) 天 · (发言|投票) ──")
NIGHT_HDR = re.compile(r"── 第 (\d+) 夜 ──")
VOTE = re.compile(r"^\s*(玩家\d+)\s*投\s*(玩家\d+)\s*$")
SEER_CHECK = re.compile(r"^\s*预言家验\s*(玩家\d+)\s*→\s*(\S+)\s*$")
WOLF_KILL = re.compile(r"^\s*狼队刀[：:]\s*(玩家\d+)\s*$")
KNIFE_EMPTY = "空刀"
CLAIM = re.compile(r"我(?:是|跳)(普通村民|平民|村民|预言家|女巫|狼人)")
GOD_ROLES = {"预言家", "女巫"}


def parse_game(game):
    """把一局的 history 文本行解析成结构化事件。"""
    roles = game.get("roles") or {}
    wolves = {p for p, r in roles.items() if r == "狼人"}
    gods = {p for p, r in roles.items() if r in GOD_ROLES}

    votes = []          # (day, voter, target)
    seer_reports = []   # (day, target, result)
    wolf_kills = []     # (night, target)
    claims = defaultdict(list)  # player -> [(day, claimed_role)]
    day = 0
    section = ""
    for line in game.get("history") or []:
        line = str(line)
        m = DAY_HDR.search(line)
        if m:
            day = int(m.group(1))
            section = m.group(2)
            continue
        m = NIGHT_HDR.search(line)
        if m:
            # 夜晚也要记天数：预言家验人/狼刀都发生在「第 N 夜」，
            # 早期只置 section 不记 day，导致查杀全被算到第 0 天、跟票率恒为 0。
            day = int(m.group(1))
            section = "夜"
            continue
        m = VOTE.match(line)
        if m and section == "投票":
            votes.append((day, m.group(1), m.group(2)))
            continue
        m = SEER_CHECK.match(line)
        if m:
            seer_reports.append((day, m.group(1), m.group(2)))
            continue
        m = WOLF_KILL.match(line)
        if m:
            wolf_kills.append((day, m.group(1)))
            continue
        if section == "发言":
            m = CLAIM.search(line)
            if m and "：" in line:
                player = line.strip().split("：", 1)[0]
                claims[player].append((day, m.group(1)))
    return {
        "roles": roles, "wolves": wolves, "gods": gods,
        "votes": votes, "seer_reports": seer_reports,
        "wolf_kills": wolf_kills, "claims": claims,
        "winner": game.get("winner"),
    }


def normalize_claim(role):
    """『普通村民/平民/村民』当同一种身份，避免把同义说法误判成矛盾。"""
    return "村民" if role in ("普通村民", "平民", "村民") else role


def main(argv):
    paths = argv[1:] or ["logs/game_6p_100.json"]
    games = []
    for p in paths:
        games += json.loads(Path(p).read_text(encoding="utf-8"))
    print("  总对局：%d（%s）" % (len(games), "、".join(Path(p).name for p in paths)))

    good_votes = wolf_votes = 0          # 好人投票命中/总数
    good_vote_by_day = defaultdict(lambda: [0, 0])
    wolf_kill_god = wolf_kill_total = 0
    seer_hits = seer_hit_good_votes = seer_hit_good_total = 0
    contradictions = 0
    games_with_contradiction = 0
    claim_days = []

    for g in games:
        ev = parse_game(g)
        wolves = ev["wolves"]
        alive = set(ev["roles"])
        # ① 好人投票命中率
        for day, voter, target in ev["votes"]:
            if voter in wolves:
                continue
            alive.add(voter)
            good_vote_by_day[day][1] += 1
            if target in wolves:
                good_vote_by_day[day][0] += 1
                good_votes += 1
            else:
                wolf_votes += 1
        # ② 预言家查杀 → 当天好人有没有跟票
        for day, target, result in ev["seer_reports"]:
            if "狼" not in str(result):
                continue
            seer_hits += 1
            day_votes = [(v, t) for d, v, t in ev["votes"] if d == day and v not in wolves]
            seer_hit_good_total += len(day_votes)
            seer_hit_good_votes += sum(1 for v, t in day_votes if t == target)
        # ③ 狼刀命中神职率
        for night, target in ev["wolf_kills"]:
            wolf_kill_total += 1
            if target in ev["gods"]:
                wolf_kill_god += 1
        # ④ 自称身份矛盾
        bad = 0
        for player, lst in ev["claims"].items():
            roles = {normalize_claim(r) for _, r in lst}
            if len(roles) > 1:
                bad += 1
                contradictions += 1
                claim_days.append((lst[0][1], sorted(roles)))
        if bad:
            games_with_contradiction += 1

    n = len(games)
    print("\n  ── ① 好人投票命中率（投到真狼的比例）──")
    total_good = good_votes + wolf_votes
    if total_good:
        hit = good_votes / total_good
        print("     %d 张好人票，命中 %d 张 = %.1f%%" % (total_good, good_votes, hit * 100))
        # 随机基线：按 6 人局 2 狼 / 12 人局 4 狼 粗略取「存活狼占比」
        print("     随机基线约：6 人局 33%、12 人局 36%（2/5、4/11）")
        print("     逐日：", " ｜ ".join(
            "第%d天 %.0f%%（%d票）" % (d, (v[0] / v[1] * 100) if v[1] else 0, v[1])
            for d, v in sorted(good_vote_by_day.items())))
    else:
        print("     无有效投票")

    print("\n  ── ② 预言家查杀后的跟票率 ──")
    if seer_hits:
        print("     查杀次数 %d；当天好人共投 %d 张，其中 %d 张投给被查杀者 = %.1f%%"
              % (seer_hits, seer_hit_good_total, seer_hit_good_votes,
                 seer_hit_good_votes / max(1, seer_hit_good_total) * 100))
    else:
        print("     没有解析到查杀记录")

    print("\n  ── ③ 狼刀命中神职率 ──")
    if wolf_kill_total:
        print("     刀了 %d 次，命中预言家/女巫 %d 次 = %.1f%%"
              % (wolf_kill_total, wolf_kill_god, wolf_kill_god / wolf_kill_total * 100))
        print("     随机基线约：6 人局 33%（2 神/6 人）、12 人局 17%（2 神/12 人）")

    print("\n  ── ④ 自称身份前后矛盾 ──")
    print("     出现矛盾的局：%d / %d（%.0f%%）；矛盾玩家次数 %d"
          % (games_with_contradiction, n, games_with_contradiction / n * 100, contradictions))
    if claim_days[:5]:
        print("     样例：", "; ".join("%s 说了 %s" % (d, roles) for d, roles in claim_days[:5]))


if __name__ == "__main__":
    main(sys.argv)
