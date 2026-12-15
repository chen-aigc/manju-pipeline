# -*- coding: utf-8 -*-
"""多个 AI 打一局狼人杀。

复用管线里已有的三样东西：
    · 插件层      每个 AI 玩家可以用不同模型（script 插件）
    · 成本记账    每一次调用花了多少 token / 多少钱
    · 状态机      狼人杀的阶段推进本身就是状态机

不做的部分（写清楚，避免越界）：
    · 不出画面：这个模块只产出文字对局，不生成图/视频
    · 不做真人玩家：所有玩家都是 AI
"""
import json
import re

from .rules import (
    GameConfig, Phase, Role, WerewolfGame,
)


SYSTEM_PROMPT = """你在玩一局狼人杀。你只能依据给你的信息行动，不要编造你没有的信息。

规则要点：
- 狼人每晚可以刀一个人，狼队互相知道身份
- 预言家每晚可以验一个人，知道他是狼人还是好人
- 女巫有一瓶解药一瓶毒药，各一次
- 白天所有人依次发言，然后投票，票最多的人出局
- 狼人杀光好人（或人数持平）即胜利；好人杀光狼人即胜利

输出要求：严格返回 JSON，不要任何多余文字。"""


def _extract_json(text):
    """从模型输出里抠出 JSON。

    模型经常在 JSON 前后加解释，或者包 ```json 代码块。
    三级剥离：直接解析 → 去代码块 → 取第一个 {...}。
    """
    text = (text or "").strip()
    if not text:
        return None

    # 1) 直接解析
    try:
        return json.loads(text)
    except Exception:  # noqa: BLE001
        pass

    # 2) 去 ``` 代码块
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except Exception:  # noqa: BLE001
            pass

    # 3) 取第一个花括号区间
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except Exception:  # noqa: BLE001
            pass
    return None


class AIPlayer:
    """一个由 LLM 驱动的玩家。

    为什么不用 ScriptProvider.generate：
        那个接口是为「把小说改成分镜剧本」设计的，
        签名要求 (source, memory, chapter, target_shots)，
        而且内部会拼剧本专用的上下文——打牌塞不进去。

        这里直接调 llm.chat()，那是更底层的对话接口，
        也让这个模块跟管线的剧本环节彻底解耦：
        换模型只需要改 config，不影响任何游戏逻辑。

    记忆隔离：
        每个玩家持有一个 PlayerMemory，只写入它亲身经历的事件。
        决策时读的是 memory，不是从 game 全局状态里过滤——
        出局者的身份从来没有进过这个对象。
    """

    def __init__(self, pid, name, provider=None, model_tag="", cache=None, traj=None,
                 model=None, base_url=None, api_key=None):
        self.pid = int(pid)
        self.name = name
        # provider 保留兼容旧调用；现在默认走 llm.chat()
        self.provider = provider
        # 跨模型对局：每个玩家可以指定自己的模型 / 接入点（不传 = 用全局 config）
        self.model = model
        self.base_url = base_url
        self.api_key = api_key
        self.model_tag = (model_tag
                          or model
                          or getattr(provider, "name", "")
                          or "llm.chat")
        self.total_cost = 0.0
        self.total_tokens = 0
        self.call_count = 0
        # 动作缓存 + 轨迹日志（可选）：传了就能做「幂等重放」，不传行为不变
        self.cache = cache
        self.traj = traj
        self.cache_hits = 0
        self.last_error = ""
        # 连续失败计数：模型没额度/鉴权失败时，用来中止空转的对局（见 GameRunner.run）
        self.fail_streak = 0
        # 角色绑定后才创建（角色由 WerewolfGame 分配）
        self.memory = None

    def bind(self, role):
        """游戏开始时绑定角色，建立私有记忆。"""
        from .memory import PlayerMemory
        self.memory = PlayerMemory(self.pid, self.name, role)
        return self.memory

    def _ask(self, prompt):
        """调一次模型，返回原始文本。

        两个可靠性机制（都只在传了 cache / traj 时生效，不改变默认行为）：
            ① 缓存命中直接返回 —— 这是「重启后重放」的核心：重放一局不花一分钱
            ② 空返回自动重试一次 —— 模型偶发吐空串，不重试会直接变成「空刀/弃票」
        """
        # ① 缓存
        if self.cache is not None:
            cached = self.cache.get(prompt)
            if cached is not None:
                self.cache_hits += 1
                if self.traj is not None:
                    self.traj.log(player=self.name, pid=self.pid,
                                  cache_hit=True, ok=bool(cached))
                return cached

        raw = ""
        attempts = 0
        last_error = ""
        for attempt in range(2):
            attempts = attempt + 1
            self.call_count += 1
            tokens = 0
            try:
                from ... import llm, config
                out = llm.chat(
                    [{"role": "user", "content": prompt}],
                    temperature=getattr(config, "GAME_TEMPERATURE", 0.9),
                    max_tokens=getattr(config, "GAME_MAX_TOKENS", 500),
                    json_mode=True,
                    model=self.model, base_url=self.base_url, api_key=self.api_key)
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)[:200]
                self.last_error = last_error
                print(f"[游戏] {self.name} 调用失败：{last_error}")
                continue

            # llm.chat 的返回形状有两种：
            #   json_mode=True  → (dict, usage)
            #   json_mode=False → (str, usage)
            # 不判断就直接用，会把整个元组当字符串处理。
            if isinstance(out, tuple):
                data, usage = out[0], (out[1] if len(out) > 1 else {})
            else:
                data, usage = out, {}

            try:
                tokens = int((usage or {}).get("total_tokens") or 0)
                self.total_tokens += tokens
            except Exception:  # noqa: BLE001
                tokens = 0

            if isinstance(data, (dict, list)):
                raw = json.dumps(data, ensure_ascii=False)
            else:
                raw = str(data or "")
            if raw.strip():
                break

        if raw.strip():
            self.fail_streak = 0
        else:
            self.fail_streak += 1
        # ② 落缓存（空结果也存：避免重放时反复重试同一个必然失败的 prompt）
        if self.cache is not None and attempts:
            self.cache.put(prompt, raw, self.total_tokens)
        if self.traj is not None:
            self.traj.log(player=self.name, pid=self.pid, cache_hit=False,
                          retry=attempts > 1, ok=bool(raw.strip()),
                          tokens=0, error=last_error)
        return raw

    # ---------------- 决策 ----------------
    def decide_wolf_kill(self, game, alive_names):
        """狼人决定刀谁。返回玩家名或 None。"""
        ctx = self.memory.to_context(game.day, "夜晚", alive_names)
        prompt = (
            SYSTEM_PROMPT + "\n\n【你的记忆（只有你经历过的）】\n"
            + ctx
            + "\n\n现在是夜晚。你是狼人，和队友决定今晚刀谁。"
            "\n只能从「存活」列表里选，不要选已离场的人。"
            "\n返回格式：{\"target\": \"玩家名\", \"reason\": \"简短理由\"}"
        )
        raw = self._ask(prompt)
        data = _extract_json(raw) or {}
        return self._norm_name(str(data.get("target") or "").strip(),
                               game, alive_only=True)

    def decide_seer_check(self, game, alive_names):
        """预言家决定验谁。返回玩家名或 None。"""
        ctx = self.memory.to_context(game.day, "夜晚", alive_names)
        prompt = (
            SYSTEM_PROMPT + "\n\n【你的记忆（只有你经历过的）】\n"
            + ctx
            + "\n\n现在是夜晚，你是预言家，决定验证谁。"
            "\n只能从「存活」列表里选，不要选已离场的人。"
            "\n返回格式：{\"target\": \"玩家名\"}"
        )
        raw = self._ask(prompt)
        data = _extract_json(raw) or {}
        return self._norm_name(str(data.get("target") or "").strip(),
                               game, alive_only=True)

    def decide_witch(self, game, alive_names, tonight_killed):
        """女巫决定用不用药。返回 dict。"""
        ctx = self.memory.to_context(game.day, "夜晚", alive_names)
        prompt = (
            SYSTEM_PROMPT + "\n\n【你的记忆（只有你经历过的）】\n"
            + ctx
            + f'\n\n现在是夜晚，你是女巫。今晚被刀的是：{tonight_killed or "没人"}'
            + "\n你可以救他（如果解药还在），或者毒一个人（如果毒药还在），或者什么都不做。"
            "\n毒人只能从「存活」列表里选，不要选已离场的人。"
            "\n返回格式：{\"heal\": true/false, \"poison\": \"玩家名或null\"}"
        )
        raw = self._ask(prompt)
        data = _extract_json(raw) or {}
        poison_name = data.get("poison")
        poison_pid = None
        if poison_name and str(poison_name).lower() not in ("null", "none", ""):
            t = self._norm_name(str(poison_name), game, alive_only=True)
            if t:
                poison_pid = t
        return {
            "heal": bool(data.get("heal")),
            "poison_pid": poison_pid,
        }

    def speak(self, game, alive_names):
        """白天发言。

        加了防复读：如果生成的发言和自己前几轮高度重合，重试一次。
        实测不加这个的话，第二天、第三天的发言会把第一天原样搬一遍。
        """
        ctx = self.memory.to_context(game.day, "白天发言", alive_names)
        prompt = (
            SYSTEM_PROMPT + "\n\n【你的记忆（只有你经历过的）】\n"
            + ctx
            + "\n\n现在是白天发言阶段，轮到你发言。"
            "\n要求："
            "\n1. 1-3 句话，像真人打狼人杀那样"
            "\n2. 针对「本轮新情况」说，不要复述上一轮已经说过的话"
            "\n3. 离场的人身份不公开，不要断言他们是好人还是狼"
            "\n4. 如果你有特殊身份可以报出来，也可以选择隐瞒"
            "\n返回格式：{\"speech\": \"你的发言\"}"
        )

        text = ""
        for attempt in range(2):
            raw = self._ask(prompt)
            data = _extract_json(raw) or {}
            text = str(data.get("speech") or "").strip()
            if not text:
                continue
            # 第一次就复读的话再来一遍，并在第二次明确要求换说法
            if not self.memory.has_said_similar(text):
                break
            prompt = (
                SYSTEM_PROMPT + "\n\n【你的记忆（只有你经历过的）】\n"
                + ctx
                + f"\n\n你刚才生成的发言和你之前说过的几乎一样：\n「{text}」\n请换一个角度，说点这轮的新判断，不要重复。"
                + "\n返回格式：{\"speech\": \"你的发言\"}"
            )

        return text or "……（没有发言）"

    def vote(self, game, alive_names):
        """投票。返回玩家名或 None。"""
        ctx = self.memory.to_context(game.day, "投票", alive_names)
        prompt = (
            SYSTEM_PROMPT + "\n\n【你的记忆（只有你经历过的）】\n"
            + ctx
            + "\n\n现在是投票阶段，你投谁出局？"
            "\n只能投「存活」列表里的人。"
            "\n返回格式：{\"vote\": \"玩家名\", \"reason\": \"简短理由\"}"
        )
        raw = self._ask(prompt)
        data = _extract_json(raw) or {}
        return self._norm_name(str(data.get("vote") or "").strip(),
                               game, alive_only=True)

    # ---------------- 工具 ----------------
    def _norm_name(self, name, game, alive_only=False):
        """把模型输出的名字对齐到真实玩家。

        模型经常写「玩家3」「3号」「C」「【C】」。
        匹配不上就返回 None，绝不去猜——猜错会污染牌局。

        Args:
            alive_only: True 时只接受活着的玩家。
                实测模型会从记忆里捞出已经出局的名字去刀/投，
                不拦住的话日志会写「刀了某某」而实际那一刀无效。
        """
        name = (name or "").strip().strip("【】[]（）() \"'")
        if not name:
            return None

        def _ok(p):
            return p is not None and (p.alive or not alive_only)

        for p in game.players.values():
            if p.name == name and _ok(p):
                return p.pid

        # 「3号」「玩家3」「#3」
        m = re.search(r"(\d+)", name)
        if m:
            pid = int(m.group(1))
            p = game.get(pid)
            if p is not None and _ok(p):
                return pid

        # 不区分大小写
        low = name.lower()
        for p in game.players.values():
            if p.name.lower() == low and _ok(p):
                return p.pid
        return None


class GameRunner:
    """驱动一局游戏跑完。

    记忆隔离的核心在这里：
        游戏开始时给每个 AI 绑定角色、建私有记忆；
        之后每发生一件事（发言、死亡、投票出局），
        由这里**逐个通知**还活着的玩家。
        AI 决策时读自己的记忆，不读 game 全局状态。
    """

    def __init__(self, players, config=None, seeder=None, verbose=True):
        self.players = {p.pid: p for p in players}
        self.config = config or GameConfig()
        self.verbose = verbose
        self.game = WerewolfGame(
            self.config,
            names=[p.name for p in players],
            seed=seeder)
        self.log = []
        self.abort_reason = ""
        self._bind_players()

    def _bind_players(self):
        """给每个 AI 绑定角色，并写入开局时该知道的私有信息。

        只有在开局这一刻，引擎才「按角色分发」信息：
            狼人     → 队友是谁
            预言家   → 无（还没验过）
            女巫     → 药量
            村民     → 无
        """
        g = self.game
        wolves = [p for p in g.players.values()
                  if p.role.value == Role.WEREWOLF.value]
        wolf_names = [p.name for p in wolves]

        for p in self.players.values():
            game_player = g.get(p.pid)
            if game_player is None:
                continue
            mem = p.bind(game_player.role)
            role = game_player.role
            if role is Role.WEREWOLF:
                mem.set_private("teammates",
                                [n for n in wolf_names if n != p.name])
            elif role is Role.WITCH:
                mem.set_private("antidote_left", True)
                mem.set_private("poison_left", True)

    # ---------------- 事件通知 ----------------
    def _alive_names(self):
        return [p.name for p in self.game.alive()]

    def _notify_speech(self, day, speaker, text):
        """公开发言：所有还活着的玩家都听到（包括发言者自己）。"""
        for p in self.players.values():
            mem = p.memory
            if mem is None:
                continue
            # 出局的人听不到之后的发言（他们不再参与）
            game_player = self.game.get(p.pid)
            if game_player is None or not game_player.alive:
                continue
            mem.observe_speech(day, speaker, text)

    def _notify_death(self, day, names):
        """夜晚死亡：只记名字，不带身份。"""
        for p in self.players.values():
            mem = p.memory
            if mem is None:
                continue
            game_player = self.game.get(p.pid)
            if game_player is None or not game_player.alive:
                continue
            mem.observe_death(day, names)

    def _notify_execution(self, day, name):
        """投票出局：只记名字，不带身份。"""
        for p in self.players.values():
            mem = p.memory
            if mem is None:
                continue
            game_player = self.game.get(p.pid)
            if game_player is None or not game_player.alive:
                continue
            mem.observe_execution(day, name)

    def _say(self, text):
        self.log.append(text)
        if self.verbose:
            print(text)

    def run(self, max_days=10):
        """跑到结束或到天数上限。"""
        g = self.game
        g.start()

        while not g.over and g.day <= max_days:
            # 所有存活玩家都连续失败 → 不是策略问题，是模型/额度挂了：中止而不是空转到上限
            alive_ps = [p for p in self.players.values()
                        if g.get(p.pid) is not None and g.get(p.pid).alive]
            if alive_ps and all(p.fail_streak >= 2 for p in alive_ps):
                self.abort_reason = (
                    "所有存活玩家的模型连续调用失败（额度/鉴权/网络），中止本局")
                self._say("  ⚠ " + self.abort_reason)
                break
            if g.phase is Phase.NIGHT:
                self._night()
                if g.over:
                    break
                # 结算并播报：resolve_night() 只往 game.history 记，
                # 不在这里打印的话，控制台上「第 N 夜」后面直接就是
                # 「第 N 天发言」，谁死了完全看不出来。
                deaths = g.resolve_night()
                if deaths:
                    names = [g.get(d).name for d in deaths if g.get(d)]
                    self._say(f'  ☠ 本夜死亡：{"、".join(names)}')
                    # 死亡是公开信息，但只公开「谁死了」，不公开身份
                    self._notify_death(g.day, names)
                else:
                    self._say("  ☽ 平安夜")
                if g.over:
                    break

            if g.phase is Phase.DAY_SPEECH:
                self._speeches()
                g.start_vote()

            if g.phase is Phase.DAY_VOTE:
                self._vote()
                if g.over:
                    break

        self._say("")
        self._say("=== 终局 ===")
        self._say(g.summary())
        roles = "  ".join(f"{p.name}={p.role.value}"
                          for p in g.players.values())
        self._say("身份：" + roles)
        return g

    # ---------------- 各阶段 ----------------
    def _night(self):
        g = self.game
        self._say("")
        self._say(f"── 第 {g.day} 夜 ──")
        alive_names = self._alive_names()

        # 狼刀：由第一个活着的狼人代表狼队决策
        wolves = g.alive_wolves()
        if wolves:
            rep = self.players.get(wolves[0].pid)
            if rep:
                target = rep.decide_wolf_kill(g, alive_names)
                # 先校验再打印：模型可能选了一个已经出局的名字
                # （记忆里残留的旧名字），必须先确认是活人，
                # 否则日志会写「狼队刀了某某」，实际那一刀根本没生效。
                if target and g.get(target) and g.get(target).alive:
                    g.submit_wolf_kill(target)
                    self._say(f"  狼队刀：{g.get(target).name}")
                elif target:
                    self._say("  狼队想刀 %s，但他已出局，本夜空刀"
                              % (g.get(target).name if g.get(target)
                                 else target))
                else:
                    self._say("  狼队：未给出有效目标（模型输出无法解析），本夜空刀")

        # 预言家验人
        seers = g.alive_by_role(Role.SEER)
        if seers:
            seer = seers[0]
            ai = self.players.get(seer.pid)
            if ai:
                target = ai.decide_seer_check(g, alive_names)
                if target and g.get(target) and g.get(target).alive:
                    res = g.submit_seer_check(seer.pid, target)
                    self._say(f'  预言家验 {g.get(target).name} → {"狼人" if res else "好人"}')
                    # 查验结果只写进预言家自己的记忆
                    if ai.memory is not None:
                        checks = list(ai.memory.private.get("checks") or [])
                        checks.append({"target": g.get(target).name,
                                       "is_werewolf": bool(res)})
                        ai.memory.set_private("checks", checks)
                elif target:
                    self._say("  预言家想验 %s，但他已出局，本夜不验"
                              % (g.get(target).name if g.get(target)
                                 else target))
                else:
                    self._say("  预言家：未给出有效目标，本夜不验")

        # 女巫用药
        witches = g.alive_by_role(Role.WITCH)
        if witches:
            w = witches[0]
            ai = self.players.get(w.pid)
            if ai:
                # 今晚被刀的是谁：这是规则给女巫的信息
                killed_name = None
                if g.night and g.night.wolf_target is not None:
                    kt = g.get(g.night.wolf_target)
                    killed_name = kt.name if kt else None

                act = ai.decide_witch(g, alive_names, killed_name)
                # 毒药目标同样要校验：毒已出局的人没有意义
                poison_pid = act.get("poison_pid")
                if poison_pid and (g.get(poison_pid) is None
                                   or not g.get(poison_pid).alive):
                    self._say("  女巫想毒 %s，但他已出局，这瓶毒药没有用出去"
                              % (g.get(poison_pid).name
                                 if g.get(poison_pid) else poison_pid))
                    poison_pid = None

                if act.get("heal") or poison_pid:
                    g.submit_witch(w.pid, heal=act.get("heal", False),
                                   poison_target=poison_pid)
                    bits = []
                    if act.get("heal"):
                        bits.append("用解药")
                        if ai.memory is not None:
                            ai.memory.set_private("antidote_left", False)
                    if poison_pid:
                        bits.append(f"毒 {g.get(poison_pid).name}")
                        if ai.memory is not None:
                            ai.memory.set_private("poison_left", False)
                    self._say("  女巫：" + "，".join(bits))

    def _speeches(self):
        g = self.game
        self._say("")
        self._say(f"── 第 {g.day} 天 · 发言 ──")
        for p in g.alive():
            ai = self.players.get(p.pid)
            if not ai:
                continue
            alive_names = self._alive_names()
            text = ai.speak(g, alive_names)
            g.submit_speech(p.pid, text)
            self._say(f"  {p.name}：{text}")
            # 发言是公开信息，说完整句话再通知所有人
            self._notify_speech(g.day, p.name, text)

    def _vote(self):
        g = self.game
        self._say("")
        self._say(f"── 第 {g.day} 天 · 投票 ──")
        alive_names = self._alive_names()
        for p in g.alive():
            ai = self.players.get(p.pid)
            if not ai:
                continue
            target = ai.vote(g, alive_names)
            if target:
                g.submit_vote(p.pid, target)
                self._say(f"  {p.name} 投 {g.get(target).name}")
            else:
                self._say(f"  {p.name} 弃票")

        # 结算并播报，同上：resolve_vote() 只记 history，不打印的话
        # 投票列表后面接不上「谁被投出去了」这个结论。
        out = g.resolve_vote()
        if out:
            p = g.get(out)
            name = p.name if p else str(out)
            self._say(f"  ⚖ 投票出局：{name}")
            # 出局也是公开信息——但只公开是谁，不公开身份
            self._notify_execution(g.day, name)
        else:
            self._say("  ⚖ 平票或无有效票，本轮不出人")

    # ---------------- 统计 ----------------
    def cost_report(self):
        rows = []
        total_tok = 0
        for p in self.players.values():
            rows.append(f"{p.name}（{p.model_tag}）：{p.call_count} 次调用，{p.total_tokens} tokens")
            total_tok += p.total_tokens
        rows.append(f"合计：{sum(p.call_count for p in self.players.values())} 次调用，{total_tok} tokens")
        return "\n".join(rows)
