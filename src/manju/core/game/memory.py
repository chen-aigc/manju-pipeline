# -*- coding: utf-8 -*-
"""狼人杀 · 玩家记忆。

为什么需要独立的记忆对象，而不是每次从 game 里临时构造视图：

    临时构造 = 从「拥有全部真相的全局状态」里挑字段给模型。
    今天挑对了，明天加了个字段忘了排除，身份就漏出去了。
    而且游戏结束后回头看，无法证明「这个 AI 当时到底知道什么」——
    因为它的输入是运行时才算出来的，没有留痕。

    独立记忆 = 每个 AI 只持有自己亲身经历的事实。
    出局只记名字不记身份，别人的身份根本没进过这个对象。
    想作弊都没有来源。

两个原则：
    1. 只写「这个玩家有理由感知到的事件」（加法，不是减法）
    2. 出局/死亡只记录名字，不记录真实身份——除非他本来就是我的队友
"""
from dataclasses import dataclass, field
from typing import Dict, List



@dataclass
class Speech:
    day: int
    speaker: str
    text: str


@dataclass
class DeathEvent:
    day: int
    names: List[str] = field(default_factory=list)


@dataclass
class ExecutionEvent:
    day: int
    name: str = ""


class PlayerMemory:
    """一个 AI 玩家的私有记忆。

    写入的接口都是「观察」语义：observe_speech / observe_death / ...
    调用方（engine）负责在事件发生时通知每一个活着的玩家。
    """

    def __init__(self, pid, name, role):
        self.pid = int(pid)
        self.name = str(name)
        self.role = role
        # 我听到的公开发言（按时间顺序）
        self.speeches: List[Speech] = []
        # 我经历的夜晚死亡（只有名字）
        self.deaths: List[DeathEvent] = []
        # 我看到的投票出局（只有名字，不含身份）
        self.executions: List[ExecutionEvent] = []
        # 我自己说过的话（用来防止复读）
        self.my_speeches: List[str] = []
        # 我的私有信息：队友、查验结果、药量
        self.private: Dict[str, object] = {}

    # ---------------- 写入 ----------------
    def observe_speech(self, day, speaker, text):
        text = (text or "").strip()
        if not text:
            return
        if speaker == self.name:
            self.my_speeches.append(text)
        self.speeches.append(Speech(day=int(day), speaker=speaker, text=text))

    def observe_death(self, day, names):
        names = [n for n in (names or []) if n]
        if names:
            self.deaths.append(DeathEvent(day=int(day), names=names))

    def observe_execution(self, day, name):
        """记录投票出局。

        注意：这里只收名字，调用方不得传入角色。
        接口签名上就没有 role 参数——想泄露都传不进来。
        """
        if name:
            self.executions.append(ExecutionEvent(day=int(day), name=name))

    def set_private(self, key, value):
        self.private[str(key)] = value

    # ---------------- 读取 ----------------
    def recent_speeches(self, n=6):
        """最近 n 条公开发言（含自己说的）。"""
        return self.speeches[-int(n):] if n > 0 else []

    def others_recent_speeches(self, n=6):
        """最近 n 条别人说的话（用于防止复读自己的内容）。"""
        out = [s for s in self.speeches if s.speaker != self.name]
        return out[-int(n):]

    def dead_names(self):
        out = []
        for d in self.deaths:
            for n in d.names:
                if n not in out:
                    out.append(n)
        return out

    def executed_names(self):
        return [e.name for e in self.executions if e.name]

    def has_said_similar(self, text, ratio=0.8):
        """判断这句话是不是在重复自己之前说过的。

        用简单的字符集合重合度，不做语义判断——
        目的只是拦住「原样照搬上一轮」，不是识别同义改写。
        """
        text = (text or "").strip()
        if not text or not self.my_speeches:
            return False
        cur = set(text)
        for old in self.my_speeches[-3:]:
            base = set(old)
            if not base:
                continue
            overlap = len(cur & base) / max(1, len(cur | base))
            if overlap >= float(ratio):
                return True
        return False

    # ---------------- 渲染 ----------------
    def to_context(self, day, phase, alive_names):
        """把记忆压成给模型看的文本。

        Args:
            day:         当前第几天
            phase:       当前阶段
            alive_names: 当前存活玩家名（由引擎传入，不是我推断的）
        """
        lines = []
        lines.append(f"第 {day} 天 {phase}。")
        lines.append(f"你是 {self.name}，身份：{self.role.value}。")

        alive = list(alive_names or [])
        lines.append(f'存活：{"、".join(alive)}')

        # 出局/死亡的人和存活列表是互补的，
        # 但只列名字，绝不带身份。
        departed = []
        for n in self.dead_names():
            if n not in departed:
                departed.append(n)
        for n in self.executed_names():
            if n not in departed:
                departed.append(n)
        departed = [n for n in departed if n not in alive]
        if departed:
            lines.append(f'已离场（身份不公开，不要断言他们是好是狼）：{"、".join(departed)}')

        # 私有信息
        if self.private:
            bits = []
            if self.private.get("teammates"):
                bits.append("你的狼队友是：" + "、".join(
                    self.private["teammates"]))
            for c in self.private.get("checks") or []:
                bits.append(f'你查验 {c["target"]}：{"狼人" if c["is_werewolf"] else "好人"}')
            if "antidote_left" in self.private:
                bits.append(f'解药：{"有" if self.private["antidote_left"] else "无"}；毒药：{"有" if self.private["poison_left"] else "无"}')
            if bits:
                lines.append("你的私有信息：" + "；".join(bits))
        else:
            lines.append("你没有额外的私有信息。")

        # 夜晚死亡
        if self.deaths:
            for d in self.deaths:
                lines.append(f'第 {d.day} 夜死亡：{"、".join(d.names)}')
        # 投票出局
        if self.executions:
            for e in self.executions:
                lines.append(f"第 {e.day} 天投票出局：{e.name}")

        # 最近发言
        recent = self.recent_speeches(8)
        if recent:
            lines.append("最近的公开发言（越靠后越近）：")
            for s in recent:
                mark = "（你）" if s.speaker == self.name else ""
                lines.append(f"  {s.speaker}{mark}：{s.text}")
        else:
            lines.append("还没有人发过言。")

        return "\n".join(lines)

    def __repr__(self):
        return (f"<PlayerMemory {self.name}({self.role.value}) speeches={len(self.speeches)} deaths={len(self.deaths)} execs={len(self.executions)}>")
