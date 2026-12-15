# -*- coding: utf-8 -*-
"""跨模型狼人杀测试：模型规格解析 / 座位分配 / llm 覆盖参数 / 汇总口径。"""
import importlib.util
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from manju import config, llm  # noqa: E402
from manju.core.game.cli import build_config, make_players, parse_model_specs  # noqa: E402


def test_parse_model_specs(monkeypatch):
    monkeypatch.setattr(config, "ARK_BASE_URL", "https://ark.example/v3")
    monkeypatch.setattr(config, "ARK_API_KEY", "ark-key")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://ds.example/v1")
    monkeypatch.setattr(config, "LLM_API_KEY", "ds-key")
    specs = parse_model_specs("deepseek:deepseek-flash,ark:doubao-seed-2-1-pro,glm-5-4")
    assert len(specs) == 3
    assert specs[0]["base_url"] == "https://ds.example/v1" and specs[0]["api_key"] == "ds-key"
    assert specs[1]["base_url"] == "https://ark.example/v3" and specs[1]["api_key"] == "ark-key"
    # 裸模型名 = 用全局配置（base_url/api_key 为 None）
    assert specs[2]["model"] == "glm-5-4" and specs[2]["base_url"] is None


def test_make_players_assigns_models_cyclically():
    cfg = build_config(6)
    specs = [{"model": "m1", "base_url": "u1", "api_key": "k1", "tag": "a:m1"},
             {"model": "m2", "base_url": "u2", "api_key": "k2", "tag": "b:m2"}]
    players = make_players(cfg, models=specs)
    assert [p.model for p in players] == ["m1", "m2", "m1", "m2", "m1", "m2"]
    assert [p.model_tag for p in players] == ["a:m1", "b:m2", "a:m1", "b:m2", "a:m1", "b:m2"]
    assert players[0].base_url == "u1" and players[1].api_key == "k2"


def test_make_players_default_uses_global_model():
    cfg = build_config(6)
    players = make_players(cfg)
    assert all(p.model is None for p in players)
    assert all(p.model_tag == "llm.chat" for p in players)


def test_llm_chat_uses_override(monkeypatch):
    calls = []

    def fake_post(url, payload, key, timeout):
        calls.append({"url": url, "payload": payload, "key": key})
        return {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 3}}

    monkeypatch.setattr(llm, "_post", fake_post)
    monkeypatch.setattr(config, "LLM_API_KEY", "global-key")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://global/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "global-model")

    # 不传覆盖：走全局
    llm.chat([{"role": "user", "content": "hi"}], json_mode=False)
    assert calls[-1]["key"] == "global-key"
    assert calls[-1]["payload"]["model"] == "global-model"

    # 传覆盖：每个玩家自己的模型
    llm.chat([{"role": "user", "content": "hi"}], json_mode=False,
             model="ark-model", base_url="https://ark/v3", api_key="ark-key")
    assert calls[-1]["url"] == "https://ark/v3/chat/completions"
    assert calls[-1]["key"] == "ark-key"
    assert calls[-1]["payload"]["model"] == "ark-model"


def test_cross_model_summary():
    """汇总口径：用两份手工构造的对局记录验证投票命中/胜负统计。"""
    spec = importlib.util.spec_from_file_location(
        "ww_cross", str(ROOT / "tools" / "ops" / "狼人杀跨模型对比.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    metrics = mod._load_metrics_parser()

    game = {
        "winner": "好人阵营",
        "roles": {"玩家1": "狼人", "玩家2": "狼人", "玩家3": "预言家",
                  "玩家4": "女巫", "玩家5": "村民", "玩家6": "村民"},
        "models": {"玩家1": "A", "玩家2": "B", "玩家3": "A",
                   "玩家4": "B", "玩家5": "A", "玩家6": "B"},
        "player_stats": {"玩家1": {"calls": 5, "tokens": 100},
                         "玩家2": {"calls": 7, "tokens": 200}},
        "history": [
            "── 第 1 夜 ──",
            "  狼队刀：玩家3",
            "  预言家验 玩家1 → 狼人",
            "── 第 1 天 · 投票 ──",
            "  玩家4 投 玩家1",
            "  玩家5 投 玩家1",
            "  玩家6 投 玩家3",
        ],
    }
    agg = mod.summarize([game], metrics)
    # A = 玩家1(狼)/玩家3(预言家)/玩家5(村民) 三座位；B = 玩家2/4/6 三座位
    assert agg["A"]["games"] == 3 and agg["B"]["games"] == 3
    # 好人票：玩家4(B)、玩家5(A)、玩家6(B) 三张；命中玩家1 两张
    assert agg["A"]["votes_good"] == 1 and agg["A"]["votes_good_hit"] == 1
    assert agg["B"]["votes_good"] == 2 and agg["B"]["votes_good_hit"] == 1
    # 好人阵营胜 → 4 个好人算赢：玩家3/5 属 A，玩家4/6 属 B；两只狼不算
    assert agg["A"]["wins"] == 2 and agg["B"]["wins"] == 2
    # 狼刀命中神职：玩家3 是预言家，两只狼都记一次（口径：狼队共同承担）
    assert agg["A"]["wolf_kills"] == 1 and agg["A"]["wolf_kills_god"] == 1
    assert agg["B"]["wolf_kills"] == 1 and agg["B"]["wolf_kills_god"] == 1

def test_llm_chat_temperature_fallback(monkeypatch):
    """有的模型（Kimi-K3）只允许 temperature=1：400 后自动改参数重试一次。"""
    import io
    import urllib.error

    calls = []

    def fake_post(url, payload, key, timeout):
        calls.append(dict(payload))
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                url, 400, "Bad Request", {}, io.BytesIO(
                    '{"error":{"message":"invalid temperature: only 1 is allowed"}}'.encode("utf-8")))
        return {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 1}}

    monkeypatch.setattr(llm, "_post", fake_post)
    monkeypatch.setattr(config, "LLM_API_KEY", "k")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://x/v1")
    out = llm.chat([{"role": "user", "content": "hi"}], temperature=0.9, json_mode=False)
    assert out[0] == "ok"
    assert calls[0]["temperature"] == 0.9 and calls[1]["temperature"] == 1


def test_llm_chat_missing_content_returns_empty(monkeypatch):
    """只回 reasoning_content、没有 content 的模型不应抛 KeyError。"""
    monkeypatch.setattr(llm, "_post", lambda *a, **k: {
        "choices": [{"message": {"reasoning_content": "thinking"}}], "usage": {}})
    monkeypatch.setattr(config, "LLM_API_KEY", "k")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://x/v1")
    out = llm.chat([{"role": "user", "content": "hi"}], json_mode=False)
    assert out[0] == ""


def test_runner_aborts_when_all_models_fail():
    """模型全挂（额度/鉴权）时必须在 2 轮内中止，不能空转到 max_days。"""
    from manju.core.game.engine import AIPlayer, GameRunner

    def broken(self, prompt):
        self.fail_streak += 1
        self.last_error = "HTTP 401 额度用尽"
        return ""

    orig = AIPlayer._ask
    AIPlayer._ask = broken
    try:
        cfg = build_config(6)
        players = make_players(cfg)
        runner = GameRunner(players, cfg, seeder=1, verbose=False)
        g = runner.run(max_days=10)
    finally:
        AIPlayer._ask = orig
    assert g.winner is None
    assert "连续调用失败" in runner.abort_reason
    assert g.day <= 2

def test_parse_model_specs_official_providers(monkeypatch):
    """六家官方渠道各自映射到正确的 base_url / key / tag。"""
    monkeypatch.setattr(config, "MIMO_BASE_URL", "https://mimo/v1")
    monkeypatch.setattr(config, "MIMO_API_KEY", "k-mimo")
    monkeypatch.setattr(config, "MOONSHOT_BASE_URL", "https://kimi/v1")
    monkeypatch.setattr(config, "MOONSHOT_API_KEY", "k-kimi")
    monkeypatch.setattr(config, "GLM_BASE_URL", "https://glm/v4")
    monkeypatch.setattr(config, "GLM_API_KEY", "k-glm")
    monkeypatch.setattr(config, "DASHSCOPE_BASE_URL", "https://qwen/v1")
    monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "k-qwen")
    monkeypatch.setattr(config, "MINIMAX_BASE_URL", "https://mm/v1")
    monkeypatch.setattr(config, "MINIMAX_API_KEY", "k-mm")
    specs = parse_model_specs("mimo:mimo-v2.6-pro,kimi:kimi-k3,glm:glm-5.3,glm-x:no,qwen:qwen3.8-max,minimax:MiniMax-M3")
    assert specs[0] == {"model": "mimo-v2.6-pro", "base_url": "https://mimo/v1", "api_key": "k-mimo", "tag": "mimo:mimo-v2.6-pro"}
    assert specs[1]["base_url"] == "https://kimi/v1" and specs[1]["api_key"] == "k-kimi"
    assert specs[2]["base_url"] == "https://glm/v4" and specs[2]["api_key"] == "k-glm"
    assert specs[4]["base_url"] == "https://qwen/v1" and specs[4]["api_key"] == "k-qwen"
    assert specs[5]["base_url"] == "https://mm/v1" and specs[5]["api_key"] == "k-mm"
    # 百炼托管（GLM-5.3 等）：与 qwen 共用 DashScope 的 base/key
    b = parse_model_specs("bailian:glm-5.3")[0]
    assert b["base_url"] == "https://qwen/v1" and b["api_key"] == "k-qwen"
    assert b["tag"] == "bailian:glm-5.3"

