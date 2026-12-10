# -*- coding: utf-8 -*-
"""对局运行时（动作缓存 / 轨迹 / 幂等重放）的测试。

为什么要测：
    这两个机制看着简单，但一旦「key 算错」或「写盘不原子」，
    表现是「重放结果和第一次不一样」—— 这种 bug 在 agent 系统里最难查，
    所以用假 LLM 把重放行为钉死，不依赖网络和真实模型。
"""
import sys
from pathlib import Path


sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju.core.game.runtime import ActionCache, Trajectory, prompt_hash  # noqa: E402


def test_cache_hit_miss(tmp_path):
    c = ActionCache(tmp_path / "c.jsonl")
    assert c.get("prompt-A") is None      # 未命中
    c.put("prompt-A", '{"x": 1}', 10)
    assert c.get("prompt-A") == '{"x": 1}'
    st = c.stats()
    assert st["hits"] == 1 and st["misses"] == 1
    c.close()


def test_cache_survives_reload(tmp_path):
    path = tmp_path / "c.jsonl"
    c = ActionCache(path)
    c.put("p1", "r1", 5)
    c.close()
    # 模拟进程重启：重新打开同一个文件
    c2 = ActionCache(path)
    assert c2.get("p1") == "r1"
    # 追加写，不重复写同一个 key
    c2.put("p1", "r2", 5)
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
    c2.close()


def test_cache_skips_broken_line(tmp_path):
    """崩溃时最后一行可能只写了一半，不能因此整个文件读不了。"""
    path = tmp_path / "c.jsonl"
    path.write_text('{"h": "%s", "r": "ok"}\n{"h": "broken' % prompt_hash("q"),
                    encoding="utf-8")
    c = ActionCache(path)
    assert c.get("q") == "ok"
    c.close()


def test_trajectory_summary(tmp_path):
    t = Trajectory(tmp_path / "t.jsonl")
    t.log(player="p1", cache_hit=False, ok=True)
    t.log(player="p2", cache_hit=True, ok=True)
    t.log(player="p3", cache_hit=False, retry=True, ok=False)
    s = t.summary()
    assert s["steps"] == 3
    assert s["cache_hits"] == 1
    assert s["llm_calls"] == 2
    assert s["retries"] == 1
    assert s["empty"] == 1
    t.close()


def test_replay_is_deterministic(tmp_path, monkeypatch):
    """同一局跑两次：第二次零模型调用，且胜负/天数/历史完全一致。"""
    from manju.core.game import cli
    from manju.core.game.rules import GameConfig

    calls = {"n": 0}

    def fake_chat(messages, **kw):
        calls["n"] += 1
        prompt = messages[0]["content"]
        # 固定策略：能让局跑完且不依赖真实模型
        if "刀谁" in prompt:
            data = {"target": "玩家1", "reason": "test"}
        elif "验证谁" in prompt:
            data = {"target": "玩家2"}
        elif "女巫" in prompt:
            data = {"heal": False, "poison": None}
        elif "投票" in prompt:
            data = {"vote": "玩家1", "reason": "test"}
        else:
            data = {"speech": "测试发言 %d" % len(prompt) % 100}
        return data, {"total_tokens": 11}

    monkeypatch.setattr("manju.llm.chat", fake_chat)
    # AIPlayer 内部是 `from ... import llm`，取的是模块属性，需要一并替换
    import manju.llm as llm_mod
    monkeypatch.setattr(llm_mod, "chat", fake_chat, raising=False)

    cfg = GameConfig(n_werewolf=1, n_villager=2, n_seer=1, n_witch=0)
    cache_dir = str(tmp_path / "cache")
    r1 = cli.run_one(cfg, 4242, verbose=False, cache_dir=cache_dir)
    r2 = cli.run_one(cfg, 4242, verbose=False, cache_dir=cache_dir)

    assert r2["calls"] == 0, "重放不应该再调模型"
    assert r1["winner"] == r2["winner"]
    assert r1["days"] == r2["days"]
    assert r1["history"] == r2["history"]
    assert r2["cache_hits"] > 0
