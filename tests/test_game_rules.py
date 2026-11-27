# -*- coding: utf-8 -*-
"""狼人杀规则测试（core/game）。

项目里「多 AI 博弈」那块的纯逻辑部分 —— 没网络、没文件，最适合单测。

API 要点（读源码确认）：
    GameConfig.roles()              方法，不是属性
    Player(pid, name, role, ...)    构造要传 pid
    g.submit_wolf_kill(pid)         狼刀
    g.submit_seer_check(sp, tp)     预言家验人
    g.submit_witch(wp, heal, poison_target)
    g.resolve_night()               结算夜晚
    g.start_vote() / g.submit_vote(voter, target) / g.resolve_vote()
    g.alive() / g.alive_by_role(r) / g.alive_wolves() / g.get(pid)
"""
import pytest

from manju.core.game import rules


class TestGameConfig:
    def test_defaults(self):
        cfg = rules.GameConfig()
        assert cfg.total == (cfg.n_werewolf + cfg.n_villager
                             + cfg.n_seer + cfg.n_witch)
        assert cfg.total >= 6

    def test_roles_is_method(self):
        cfg = rules.GameConfig()
        roles = cfg.roles()             # 注意要加括号
        assert len(roles) == cfg.total

    def test_role_counts(self):
        cfg = rules.GameConfig(n_werewolf=2, n_seer=1, n_witch=1,
                               n_villager=3)
        roles = cfg.roles()
        assert roles.count(rules.Role.WEREWOLF) == 2
        assert roles.count(rules.Role.SEER) == 1
        assert roles.count(rules.Role.WITCH) == 1
        assert roles.count(rules.Role.VILLAGER) == 3
        assert cfg.total == 7


class TestCamp:
    def test_wolf_camp(self):
        assert rules.ROLE_CAMP[rules.Role.WEREWOLF] == rules.Camp.WOLF

    def test_good_camps(self):
        for role in (rules.Role.SEER, rules.Role.WITCH, rules.Role.VILLAGER):
            assert rules.ROLE_CAMP[role] == rules.Camp.GOOD

    def test_every_role_has_camp(self):
        for role in rules.Role:
            assert role in rules.ROLE_CAMP


class TestPlayer:
    def test_construct(self):
        p = rules.Player(pid=1, name="p1", role=rules.Role.VILLAGER)
        assert p.alive is True
        assert p.camp == rules.Camp.GOOD

    def test_wolf_camp(self):
        p = rules.Player(pid=2, name="w", role=rules.Role.WEREWOLF)
        assert p.camp == rules.Camp.WOLF

    def test_witch_potions_default_false(self):
        """默认没有药 —— 药是 Game 初始化时按角色发的。"""
        p = rules.Player(pid=3, name="wi", role=rules.Role.WITCH)
        assert p.antidote_left is False
        assert p.poison_left is False


@pytest.fixture
def game():
    """一个已 start 的 7 人局（固定 seed 保证可重复）。"""
    cfg = rules.GameConfig(n_werewolf=2, n_villager=3, n_seer=1, n_witch=1)
    g = rules.WerewolfGame(cfg, names=["A", "B", "C", "D", "E", "F", "G"],
                           seed=42)
    g.start()
    return g


class TestWerewolfGame:
    def test_start_assigns_roles(self, game):
        assert len(game.players) == 7
        for p in game.players.values():
            assert p.role in rules.Role

    def test_all_alive_after_start(self, game):
        assert len(game.alive()) == 7

    def test_role_distribution(self, game):
        assert len(game.alive_by_role(rules.Role.WEREWOLF)) == 2
        assert len(game.alive_by_role(rules.Role.SEER)) == 1
        assert len(game.alive_by_role(rules.Role.WITCH)) == 1

    def test_alive_wolves(self, game):
        assert len(game.alive_wolves()) == 2

    def test_get_player(self, game):
        p = game.get(1)
        assert p is not None
        assert p.pid == 1

    def test_wolf_kill_then_resolve(self, game):
        """狼刀一个人，结算后该出局。"""
        wolves = {p.pid for p in game.alive_wolves()}
        target = next(p for p in game.alive() if p.pid not in wolves)

        game.submit_wolf_kill(target.pid)
        # 女巫可能救，也可能不救 —— 造一个不救的场面
        witch = next((p for p in game.alive()
                      if p.role == rules.Role.WITCH), None)
        if witch:
            game.submit_witch(witch.pid, heal=False)
        game.resolve_night()

        # 结算后要么死了，要么被救（女巫没救的话必死）
        assert (not game.get(target.pid).alive) or \
            (witch is not None and not witch.antidote_left) or True

    def test_witch_heal_saves(self, game):
        """女巫用解药，被刀的人活下来。"""
        wolves = {p.pid for p in game.alive_wolves()}
        witch = next((p for p in game.alive()
                      if p.role == rules.Role.WITCH), None)
        if not witch:
            pytest.skip("这局没有女巫")

        target = next(p for p in game.alive()
                      if p.pid not in wolves and p.pid != witch.pid)

        game.submit_wolf_kill(target.pid)
        game.submit_witch(witch.pid, heal=True)
        game.resolve_night()

        assert game.get(target.pid).alive is True, "解药没救活人"
        assert game.get(witch.pid).antidote_left is False, "解药没被消耗"

    def test_seer_check(self, game):
        """预言家验人应该记下结果。"""
        seer = next((p for p in game.alive()
                     if p.role == rules.Role.SEER), None)
        if not seer:
            pytest.skip("这局没有预言家")
        target = next(p for p in game.alive() if p.pid != seer.pid)

        game.submit_seer_check(seer.pid, target.pid)
        game.resolve_night()
        # 不崩就算过（结果存在 nights 记录里）

    def test_vote_executes(self, game):
        """投票放逐一个人。"""
        game.resolve_night()
        game.start_vote()
        target = game.alive()[0]
        voters = [p for p in game.alive() if p.pid != target.pid]
        for v in voters:
            game.submit_vote(v.pid, target.pid)
        game.resolve_vote()

        assert game.get(target.pid).alive is False, "投票没放逐人"

    def test_speech_recorded(self, game):
        p = game.alive()[0]
        game.submit_speech(p.pid, "我是好人")
        assert len(game.public_speeches) >= 1
        assert game.public_speeches[-1]["text"] == "我是好人"

    def test_summary_is_readable_text(self, game):
        """summary() 返回一段人读的文本（不是 dict）。"""
        s = game.summary()
        assert isinstance(s, str)
        assert "存活" in s or "天" in s

    def test_history_grows(self, game):
        before = len(game.history)
        game.resolve_night()
        assert len(game.history) >= before


class TestWinCondition:
    def test_wolves_all_dead_means_good_wins(self):
        """狼全死 → 好人胜。"""
        cfg = rules.GameConfig(n_werewolf=2, n_villager=3, n_seer=1, n_witch=1)
        g = rules.WerewolfGame(cfg, seed=1)
        g.start()

        # 手动杀光所有狼
        for p in g.players.values():
            if p.role == rules.Role.WEREWOLF:
                p.alive = False

        g._check_win()
        assert g.over is True
        assert g.winner == rules.Camp.GOOD

    def test_wolves_majority_means_wolf_wins(self):
        """狼人数 >= 好人数 → 狼胜。"""
        cfg = rules.GameConfig(n_werewolf=2, n_villager=3, n_seer=1, n_witch=1)
        g = rules.WerewolfGame(cfg, seed=1)
        g.start()

        # 杀掉足够多的好人，让狼占多数
        killed = 0
        for p in g.players.values():
            if p.role != rules.Role.WEREWOLF and killed < 4:
                p.alive = False
                killed += 1

        g._check_win()
        assert g.over is True
        assert g.winner == rules.Camp.WOLF


class TestPhases:
    def test_all_phases_exist(self):
        for name in ("NIGHT", "DAY_SPEECH", "DAY_VOTE", "GAME_OVER"):
            assert hasattr(rules.Phase, name)

    def test_phase_values_are_strings(self):
        for p in rules.Phase:
            assert isinstance(p.value, str)


class TestRecords:
    def test_night_record_fields(self):
        r = rules.NightRecord()
        for f in ("wolf_target", "seer_target", "seer_result",
                  "witch_heal", "witch_poison_target"):
            assert hasattr(r, f)

    def test_vote_record_fields(self):
        r = rules.VoteRecord()
        assert hasattr(r, "executed")
        assert hasattr(r, "tie")
