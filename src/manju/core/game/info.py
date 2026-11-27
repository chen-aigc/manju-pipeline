# -*- coding: utf-8 -*-
"""狼人杀 · 信息隔离。

这是整个多智能体系统里最容易出错、也最值得写清楚的一块。

问题：
    如果把完整游戏状态丢给 LLM，它就「作弊」了——
    狼人知道谁是预言家，预言家知道女巫是谁，
    好人能看见狼人的身份。这样跑出来的「博弈」全是假的。

方案：
    每个玩家只能拿到「他自己视角的投影」。视图由代码构造，
    不是在 prompt 里叮嘱「请不要看别人的身份」——
    叮嘱会被忽略，视图不会。

设计原则：
    1. 视图里出现的字段，必须都是这个角色有理由知道的
    2. 不做「过滤掉敏感字段」这种减法，而是「只挑该给的」加法
       减法容易漏（新增字段忘了过滤），加法漏不出去
    3. 狼队互相知道身份，这是规则允许的，但要单独建模
"""
from .rules import Role, Phase


def view_for_player(game, pid):
    """构造某个玩家在当前时刻能看到的全部信息。

    Args:
        game: WerewolfGame
        pid:  玩家编号

    Returns:
        dict —— 直接可以序列化喂给 LLM 的视图
    """
    me = game.get(pid)
    if me is None:
        return {}

    view = {
        "day": game.day,
        "phase": game.phase.value,
        "me": {
            "pid": me.pid,
            "name": me.name,
            "role": me.role.value,
            "alive": me.alive,
        },
        # 公开信息：谁是活的、多少人活着
        "alive_players": [
            {"pid": p.pid, "name": p.name}
            for p in game.alive()
        ],
        # 公开发言（所有人都能听到）
        "public_speeches": [
            {"day": s["day"], "name": s["name"], "text": s["text"]}
            for s in game.public_speeches
        ],
        # 公开的死亡记录
        "public_deaths": [
            {"day": game.nights[i].deaths and [game.get(d).name for d in game.nights[i].deaths] or []}
            for i in range(len(game.nights))
            if i < len(game.nights)
        ],
    }

    # 清掉空的死亡记录，避免 LLM 被空数组干扰
    view["public_deaths"] = [d for d in view["public_deaths"] if d.get("deaths")]

    private = {}

    # ---- 狼人：知道队友 ----
    if me.role is Role.WEREWOLF:
        mates = [p.name for p in game.players.values()
                 if p.role is Role.WEREWOLF and p.pid != me.pid]
        private["teammates"] = mates

    # ---- 预言家：知道自己验过谁、结果是什么 ----
    if me.role is Role.SEER:
        checks = []
        for n in game.nights:
            if n.seer_target is not None and n.seer_result is not None:
                t = game.get(n.seer_target)
                checks.append({
                    "target": t.name if t else "?",
                    "is_werewolf": bool(n.seer_result),
                })
        private["checks"] = checks

    # ---- 女巫：知道药还剩多少 ----
    if me.role is Role.WITCH:
        private["antidote_left"] = me.antidote_left
        private["poison_left"] = me.poison_left
        # 女巫今晚知道谁被刀了（这是规则给的，不是作弊）
        if game.phase is Phase.NIGHT and game.night:
            tgt = game.night.wolf_target
            if tgt is not None:
                t = game.get(tgt)
                private["tonight_killed"] = t.name if t else None

    if private:
        view["private"] = private
    else:
        # 明确告诉模型「你没有额外信息」，避免它自己脑补
        view["private"] = {}

    return view


def view_for_wolf_team(game):
    """狼队共同的决策视图（用来汇总刀谁）。

    狼队算一个整体，但玩家各拿一个视角会重复调用。
    这里单独构造一份「狼队视角」：所有狼人 + 存活玩家。
    """
    wolves = [p for p in game.players.values()
              if p.role is Role.WEREWOLF]
    return {
        "day": game.day,
        "phase": game.phase.value,
        "wolves": [{"pid": p.pid, "name": p.name, "alive": p.alive}
                   for p in wolves],
        "alive_players": [{"pid": p.pid, "name": p.name}
                          for p in game.alive()],
        "public_speeches": [
            {"day": s["day"], "name": s["name"], "text": s["text"]}
            for s in game.public_speeches
        ],
        "last_night_deaths": (
            [game.get(d).name for d in game.nights[-1].deaths]
            if game.nights else []
        ),
    }


def sanitize_view(view):
    """把视图压成紧凑的文本块，方便塞进 prompt。

    不直接 json.dumps 整个 dict：字段名和括号会占掉大量 token
    而模型真正需要的是「谁活着、谁说了什么、我知道什么」。
    """
    lines = []
    me = view.get("me") or {}
    lines.append(f'你是 {me.get("name")}（{"存活" if me.get("alive") else "出局"}），身份：{me.get("role")}')

    alive = view.get("alive_players") or []
    lines.append("存活玩家：" + "、".join(p["name"] for p in alive))

    priv = view.get("private") or {}
    if priv:
        bits = []
        if priv.get("teammates"):
            bits.append("你的狼队友是：" + "、".join(priv["teammates"]))
        if priv.get("checks"):
            for c in priv["checks"]:
                bits.append(f'你查验 {c["target"]}：{"狼人" if c["is_werewolf"] else "好人"}')
        if "antidote_left" in priv:
            bits.append(f'解药：{"有" if priv["antidote_left"] else "无"}；毒药：{"有" if priv["poison_left"] else "无"}')
        if priv.get("tonight_killed"):
            bits.append(f'今晚被刀的是：{priv["tonight_killed"]}')
        if bits:
            lines.append("你的私有信息：" + "；".join(bits))

    deaths = view.get("public_deaths") or []
    if deaths:
        for d in deaths:
            lines.append(f'第 {d.get("day")} 夜死亡：{"、".join(d.get("deaths") or [])}')
    else:
        lines.append("暂无公开死亡信息")

    speeches = view.get("public_speeches") or []
    if speeches:
        lines.append("公开发言记录：")
        for s in speeches[-12:]:      # 只留最近 12 条，避免 prompt 爆炸
            lines.append(f'  [第{s.get("day")}天] {s.get("name")}：{s.get("text")}')
    else:
        lines.append("还没有人发言")

    return "\n".join(lines)


def build_speech_prompt_view(game, pid):
    """专为「白天发言」构造的视图。

    和通用视图的区别：明确告诉模型「这一轮刚发生了什么」，
    并且把已出局的人和当前局面分开。

    为什么需要单独这一个：
        实测 AI 第二天、第三天的发言会照搬第一天——
        因为视图里只有一长串历史发言，模型没有「现在到了哪一步」的锚点，
        于是它看到的第一条强信息（第一天谁被查杀）就成了整局的主题，
        已经出局的人还在被反复讨论。
    """
    me = game.get(pid)
    if me is None:
        return ""

    lines = []

    # ---- 位置感：第几天、谁还活着、谁已经出局 ----
    alive = [p.name for p in game.alive()]
    dead = [p.name for p in game.players.values() if not p.alive]
    lines.append(f"第 {game.day} 天白天。")
    lines.append(f'存活：{"、".join(alive)}')
    if dead:
        lines.append(f'已出局（不要再去评价他们）：{"、".join(dead)}')

    # ---- 这一轮刚发生的事 ----
    fresh = []
    # 1) 昨晚死了谁
    if game.nights:
        last = game.nights[-1]
        if last.deaths:
            names = "、".join(game.get(d).name for d in last.deaths
                             if game.get(d))
            if names:
                fresh.append(f"昨晚 {names} 死亡")
        elif game.nights and game.nights[-1].wolf_target is not None:
            # 有刀但没死人 = 女巫救了
            fresh.append("昨晚平安夜（有人被救）")
    # 2) 上一次投票出了谁
    executed = None
    for v in reversed(game.votes):
        if v.executed is not None:
            executed = game.get(v.executed)
            break
    if executed:
        fresh.append(f"上一轮投票出局：{executed.name}")

    if fresh:
        lines.append("本轮新情况：" + "；".join(fresh))
    else:
        lines.append("本轮没有新的死亡或出局。")

    # ---- 我的身份 ----
    lines.append(f"你是 {me.name}，身份：{me.role.value}。")

    # ---- 我的私有信息 ----
    priv = (view_for_player(game, pid) or {}).get("private") or {}
    if priv:
        bits = []
        if priv.get("teammates"):
            bits.append("你的狼队友是：" + "、".join(priv["teammates"]))
        for c in priv.get("checks") or []:
            bits.append(f'你查验 {c["target"]}：{"狼人" if c["is_werewolf"] else "好人"}')
        if "antidote_left" in priv:
            bits.append(f'解药：{"有" if priv["antidote_left"] else "无"}；毒药：{"有" if priv["poison_left"] else "无"}')
        if bits:
            lines.append("你的私有信息：" + "；".join(bits))
    else:
        lines.append("你没有额外的私有信息。")

    # ---- 历史发言，但只保留最近两条，且标注是谁说的 ----
    recent = game.public_speeches[-6:]
    if recent:
        lines.append("最近的公开发言（越靠后越近）：")
        for s in recent:
            mark = "" if any(p.name == s["name"] and p.alive
                             for p in game.players.values()) else "（已出局）"
            lines.append(f'  {s["name"]}{mark}：{s["text"]}')
    else:
        lines.append("今天还没有人发言，你是第一个。")

    return "\n".join(lines)
