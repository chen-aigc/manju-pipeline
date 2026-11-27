# -*- coding: utf-8 -*-
"""狼人杀 · 规则引擎（纯代码，不调用任何 AI）。

为什么规则必须用代码写：
    如果让 LLM 判断「谁死了」「谁赢了」，它会编。
    规则是确定性逻辑，确定性逻辑就不该交给概率模型。
    AI 只负责「决策」和「说话」——这两件事需要理解局面、需要演技，
    而它们恰恰是代码做不了的。

这个模块不 import 任何 AI 相关的东西，可以单独测试。
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class Role(str, Enum):
    WEREWOLF = "狼人"
    VILLAGER = "村民"
    SEER = "预言家"
    WITCH = "女巫"


class Camp(str, Enum):
    WOLF = "狼人阵营"
    GOOD = "好人阵营"


class Phase(str, Enum):
    NIGHT = "夜晚"
    DAY_SPEECH = "白天发言"
    DAY_VOTE = "白天投票"
    GAME_OVER = "结束"


ROLE_CAMP = {
    Role.WEREWOLF: Camp.WOLF,
    Role.VILLAGER: Camp.GOOD,
    Role.SEER: Camp.GOOD,
    Role.WITCH: Camp.GOOD,
}


@dataclass
class Player:
    pid: int
    name: str
    role: Role
    alive: bool = True
    # 女巫的药
    antidote_left: bool = False
    poison_left: bool = False

    @property
    def camp(self):
        return ROLE_CAMP[self.role]


@dataclass
class NightRecord:
    """一夜的行动记录。"""
    wolf_target: Optional[int] = None
    seer_target: Optional[int] = None
    seer_result: Optional[bool] = None     # True=狼人
    witch_heal: bool = False
    witch_poison_target: Optional[int] = None
    deaths: List[int] = field(default_factory=list)


@dataclass
class VoteRecord:
    votes: Dict[int, int] = field(default_factory=dict)   # 投票人 → 目标
    executed: Optional[int] = None
    tie: bool = False


@dataclass
class GameConfig:
    """一局的总配置。"""
    n_werewolf: int = 2
    n_villager: int = 2
    n_seer: int = 1
    n_witch: int = 1

    @property
    def total(self):
        return self.n_werewolf + self.n_villager + self.n_seer + self.n_witch

    def roles(self):
        out = ([Role.WEREWOLF] * self.n_werewolf
               + [Role.VILLAGER] * self.n_villager
               + [Role.SEER] * self.n_seer
               + [Role.WITCH] * self.n_witch)
        return out


class WerewolfGame:
    """一局狼人杀。

    用法：
        g = WerewolfGame(GameConfig(), names=["A","B","C","D","E","F"], seed=42)
        g.start()
        while not g.over:
            ... 驱动 AI 行动 ...
    """

    def __init__(self, config=None, names=None, seed=None):
        import random
        self.config = config or GameConfig()
        self.rng = random.Random(seed)
        self.day = 0
        self.phase = Phase.NIGHT
        self.over = False
        self.winner = None         # Camp 或 None
        self.history = []          # [{"day":..,"phase":..,"event":..}]

        n = self.config.total
        names = list(names or [])
        while len(names) < n:
            names.append(f"玩家{len(names) + 1}")
        names = names[:n]

        roles = self.config.roles()
        self.rng.shuffle(roles)

        self.players = {}
        for pid in range(1, n + 1):
            role = roles[pid - 1]
            self.players[pid] = Player(
                pid=pid, name=names[pid - 1], role=role,
                antidote_left=(role is Role.WITCH),
                poison_left=(role is Role.WITCH),
            )

        self.nights = []     # [NightRecord]
        self.votes = []      # [VoteRecord]
        self.public_speeches = []   # [{"day":..,"pid":..,"text":..}]

    # ---------------- 查询 ----------------
    def alive(self):
        return [p for p in self.players.values() if p.alive]

    def alive_wolves(self):
        return [p for p in self.alive() if p.role is Role.WEREWOLF]

    def alive_by_role(self, role):
        return [p for p in self.alive() if p.role is role]

    def get(self, pid):
        return self.players.get(int(pid))

    # ---------------- 阶段 ----------------
    def start(self):
        self.day = 1
        self.phase = Phase.NIGHT
        self.nights.append(NightRecord())
        self._log(f"开局：{self.config.total} 人，{self.config.n_werewolf} 狼")

    def _log(self, event):
        self.history.append({"day": self.day,
                             "phase": self.phase.value,
                             "event": event})

    # ---------------- 夜晚 ----------------
    @property
    def night(self):
        return self.nights[-1] if self.nights else None

    def submit_wolf_kill(self, target_pid):
        """狼人刀人（由引擎汇总狼队决策后调用）。"""
        rec = self.night
        if rec is None or self.phase is not Phase.NIGHT:
            return False
        t = self.get(target_pid)
        if not t or not t.alive:
            return False
        rec.wolf_target = t.pid
        return True

    def submit_seer_check(self, seer_pid, target_pid):
        """预言家验人，返回结果（True=狼人）。"""
        rec = self.night
        seer = self.get(seer_pid)
        target = self.get(target_pid)
        if rec is None or seer is None or target is None:
            return None
        if not seer.alive or seer.role is not Role.SEER:
            return None
        if not target.alive:
            return None
        rec.seer_target = target.pid
        rec.seer_result = (target.role is Role.WEREWOLF)
        return rec.seer_result

    def submit_witch(self, witch_pid, heal=False, poison_target=None):
        """女巫用药。heal 需要解药还在，poison 需要毒药还在。"""
        rec = self.night
        w = self.get(witch_pid)
        if rec is None or w is None:
            return False
        if not w.alive or w.role is not Role.WITCH:
            return False

        if heal and w.antidote_left:
            w.antidote_left = False
            rec.witch_heal = True
        if poison_target is not None and w.poison_left:
            t = self.get(poison_target)
            if t and t.alive:
                w.poison_left = False
                rec.witch_poison_target = t.pid
        return True

    def resolve_night(self):
        """结算夜晚，返回本夜死亡名单。"""
        if self.phase is not Phase.NIGHT:
            return []
        rec = self.night
        deaths = []

        # 1) 狼刀
        if rec.wolf_target is not None:
            deaths.append(rec.wolf_target)

        # 2) 女巫解药：救下被刀的人
        if rec.witch_heal and rec.wolf_target is not None:
            deaths = [d for d in deaths if d != rec.wolf_target]

        # 3) 女巫毒药：额外死人（即使被救也会被毒死）
        if rec.witch_poison_target is not None:
            if rec.witch_poison_target not in deaths:
                deaths.append(rec.witch_poison_target)

        # 去重保序
        seen = set()
        uniq = []
        for d in deaths:
            if d in seen:
                continue
            seen.add(d)
            uniq.append(d)

        for pid in uniq:
            p = self.get(pid)
            if p and p.alive:
                p.alive = False

        rec.deaths = uniq
        names = "、".join(self.get(d).name for d in uniq) or "平安夜"
        self._log(f"第 {self.day} 夜：{names}")

        self._check_win()
        if not self.over:
            self.phase = Phase.DAY_SPEECH
            self._log("进入白天发言")
        return uniq

    # ---------------- 白天 ----------------
    def submit_speech(self, pid, text):
        p = self.get(pid)
        if p is None or not p.alive:
            return False
        self.public_speeches.append({
            "day": self.day, "pid": p.pid, "name": p.name,
            "text": str(text or "")[:500],
        })
        return True

    def submit_vote(self, voter_pid, target_pid):
        p = self.get(voter_pid)
        t = self.get(target_pid)
        if p is None or t is None or not p.alive or not t.alive:
            return False
        if self.phase is not Phase.DAY_VOTE:
            return False
        if not self.votes or self.votes[-1].executed is not None:
            self.votes.append(VoteRecord())
        self.votes[-1].votes[p.pid] = t.pid
        return True

    def start_vote(self):
        """从发言阶段进入投票阶段。"""
        if self.phase is Phase.DAY_SPEECH:
            self.phase = Phase.DAY_VOTE
            self.votes.append(VoteRecord())
            self._log("进入投票")
            return True
        return False

    def resolve_vote(self):
        """统计票数，出人。平票则不出人。"""
        if self.phase is not Phase.DAY_VOTE or not self.votes:
            return None
        rec = self.votes[-1]

        # 只统计活人的票
        counts = {}
        for voter, target in rec.votes.items():
            v = self.get(voter)
            if v is None or not v.alive:
                continue
            counts[target] = counts.get(target, 0) + 1

        if not counts:
            rec.tie = True
            self._log("无人投票")
            self._start_next_night()
            return None

        top = max(counts.values())
        winners = [t for t, c in counts.items() if c == top]

        if len(winners) > 1:
            rec.tie = True
            names = "、".join(self.get(t).name for t in winners)
            self._log(f"平票：{names}，本轮不出人")
            self._start_next_night()
            return None

        executed = winners[0]
        p = self.get(executed)
        if p and p.alive:
            p.alive = False
        rec.executed = executed
        self._log(f'投票出人：{p.name if p else "?"}（{top} 票）')

        self._check_win()
        if not self.over:
            self._start_next_night()
        return executed

    def _start_next_night(self):
        self.day += 1
        self.phase = Phase.NIGHT
        self.nights.append(NightRecord())
        self._log(f"第 {self.day} 夜开始")

    # ---------------- 胜负 ----------------
    def _check_win(self):
        wolves = len(self.alive_wolves())
        goods = len([p for p in self.alive() if p.camp is Camp.GOOD])

        if wolves == 0:
            self.over = True
            self.winner = Camp.GOOD
            self.phase = Phase.GAME_OVER
            self._log("好人阵营胜利")
        elif wolves >= goods:
            self.over = True
            self.winner = Camp.WOLF
            self.phase = Phase.GAME_OVER
            self._log("狼人阵营胜利")
        return self.over

    # ---------------- 汇总 ----------------
    def summary(self):
        lines = []
        lines.append(f"第 {self.day} 天 · {self.phase.value}")
        lines.append("存活：" + "、".join(
            f"{p.name}({p.pid})" for p in self.alive()))
        if self.over:
            lines.append(f'结果：{self.winner.value if self.winner else "?"}')
        return "\n".join(lines)
