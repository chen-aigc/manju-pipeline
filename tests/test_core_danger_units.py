# -*- coding: utf-8 -*-
"""危险操作保护（core/danger.py）单元测试。

token/哈希/过期/一次性消费/通知/历史全部离线测试；通知用 mock 捕获。
"""
import pytest

from manju import notify as notify_mod
from manju.core import danger as danger_mod
from manju.core.danger import DangerManager


@pytest.fixture
def mgr():
    return DangerManager()


class TestRequestAndWarning:
    def test_unknown_op(self, mgr):
        tok, err = mgr.request("nope.op", {})
        assert tok is None and "未知操作" in err and "resource.cleanup" in err

    def test_request_returns_token_and_metadata(self, mgr):
        res, err = mgr.request("resource.cleanup", {"max_safety": "normal"}, user="admin",
                               preview={"freed_mb": 12.34, "affected_count": 3, "summary": "共 3 项"})
        assert err == ""
        assert set(res) == {"token", "op", "name", "level", "desc", "preview", "expires_in", "warning"}
        assert res["op"] == "resource.cleanup" and res["name"] == "清理资源"
        assert res["level"] == "warn" and res["expires_in"] == danger_mod.TOKEN_TTL
        assert res["preview"] == {"freed_mb": 12.34, "affected_count": 3, "summary": "共 3 项"}
        assert res["token"] in mgr._pending
        assert mgr._pending[res["token"]]["user"] == "admin"
        w = res["warning"]
        assert "清理资源" in w and "删除临时文件/旧日志/废弃测试项目" in w
        assert "将释放：**12.3 MB**" in w and "影响条目：**3** 个" in w and "共 3 项" in w
        assert w.endswith("此操作不可撤销，请确认。")

    def test_warning_without_preview(self, mgr):
        res, _ = mgr.request("alerts.clear", {})
        w = res["warning"]
        assert "清空告警" in w and "将释放" not in w and "影响条目" not in w
        assert res["preview"] is None

    def test_warning_partial_preview(self, mgr):
        res, _ = mgr.request("trash.purge", {}, preview={"freed_mb": 0})
        w = res["warning"]
        assert "将释放" not in w and "影响条目" not in w and "此操作不可撤销" in w
        res2, _ = mgr.request("trash.purge", {}, preview={"affected_count": 2})
        assert "影响条目：**2** 个" in res2["warning"]

    def test_max_pending_evicts_oldest(self, mgr, monkeypatch):
        monkeypatch.setattr(danger_mod, "MAX_PENDING", 3)
        now = [1000.0]
        monkeypatch.setattr(danger_mod.time, "time", lambda: now[0])
        tokens = []
        for i in range(4):
            now[0] = 1000.0 + i
            res, _ = mgr.request("alerts.clear", {"i": i})
            tokens.append(res["token"])
        assert len(mgr._pending) == 3
        assert tokens[0] not in mgr._pending
        assert tokens[1] in mgr._pending and tokens[3] in mgr._pending


class TestHashParams:
    def test_none_and_empty_ignored(self, mgr):
        base = mgr._hash_params({"a": 1, "b": "x"})
        assert mgr._hash_params({"a": 1, "b": "x", "c": None}) == base
        assert mgr._hash_params({"a": 1, "b": "x", "c": []}) == base
        assert mgr._hash_params({"a": 1, "b": "x", "c": ""}) == base
        assert len(base) == 16

    def test_key_order_does_not_matter_but_values_do(self, mgr):
        assert mgr._hash_params({"a": 1, "b": 2}) == mgr._hash_params({"b": 2, "a": 1})
        assert mgr._hash_params({"a": 1}) != mgr._hash_params({"a": 2})
        assert mgr._hash_params({"a": 1}) != mgr._hash_params({"b": 1})

    def test_nested_and_non_dict(self, mgr):
        h1 = mgr._hash_params({"a": [1, 2, None], "b": {"x": None, "y": [3]}})
        h2 = mgr._hash_params({"a": [1, 2, None], "b": {"x": None, "y": [3]}})
        assert h1 == h2
        assert mgr._hash_params({"a": [1, 2]}) != mgr._hash_params({"a": [2, 1]})
        # None 在列表里保留占位，与缺少元素不同
        assert mgr._hash_params({"a": [1, None]}) != mgr._hash_params({"a": [1]})
        # 非 dict 按空参数处理
        assert mgr._hash_params(None) == mgr._hash_params({})
        assert mgr._hash_params([1, 2]) == mgr._hash_params({})
        assert mgr._hash_params({"a": 1}) != mgr._hash_params({})


class TestVerifyConsumeExpiry:
    def _req(self, mgr, params=None, op="project.delete"):
        res, _ = mgr.request(op, params if params is not None else {"name": "剧A"}, user="u")
        return res["token"]

    def test_verify_ok_with_and_without_params(self, mgr):
        tok = self._req(mgr, {"name": "剧A", "force": True})
        ok, info = mgr.verify(tok)
        assert ok is True
        assert info["op"] == "project.delete" and info["name"] == "删除项目"
        assert info["level"] == "error" and info["user"] == "u"
        assert info["params"] == {"name": "剧A", "force": True}
        assert 0 < info["expires_in"] <= danger_mod.TOKEN_TTL
        # 参数等价（多传 None / 空串）也算一致
        ok2, info2 = mgr.verify(tok, {"name": "剧A", "force": True, "x": None})
        assert ok2 is True and info2["op"] == "project.delete"

    def test_verify_param_mismatch_and_unknown(self, mgr):
        tok = self._req(mgr, {"name": "剧A"})
        ok, msg = mgr.verify(tok, {"name": "剧B"})
        assert ok is False and "参数与申请时不一致" in msg and "剧A" in msg and "剧B" in msg
        ok2, msg2 = mgr.verify("not-a-token", {})
        assert ok2 is False and "确认已过期或不存在" in msg2

    def test_expiry_cleans_up(self, mgr, monkeypatch):
        now = [2000.0]
        monkeypatch.setattr(danger_mod.time, "time", lambda: now[0])
        tok = self._req(mgr, {"name": "剧A"})
        ok, info = mgr.verify(tok)
        assert ok is True and info["expires_in"] == danger_mod.TOKEN_TTL
        now[0] = 2000.0 + danger_mod.TOKEN_TTL + 1
        ok2, msg2 = mgr.verify(tok)
        assert ok2 is False and "过期" in msg2
        assert tok not in mgr._pending
        # 过期 token 也不能被 consume
        ok3, _ = mgr.consume(tok, {"name": "剧A"})
        assert ok3 is False

    def test_consume_is_one_time(self, mgr):
        tok = self._req(mgr, {"name": "剧A"})
        # 参数不一致：不消费
        ok, msg = mgr.consume(tok, {"name": "剧B"})
        assert ok is False and tok in mgr._pending
        ok2, info2 = mgr.consume(tok, {"name": "剧A"})
        assert ok2 is True and info2["op"] == "project.delete"
        assert tok not in mgr._pending
        ok3, msg3 = mgr.consume(tok, {"name": "剧A"})
        assert ok3 is False and "过期或不存在" in msg3

    def test_consume_without_params_skips_check(self, mgr):
        tok = self._req(mgr, {"name": "剧A"})
        ok, info = mgr.consume(tok)
        assert ok is True and info["params"] == {"name": "剧A"}
        assert tok not in mgr._pending


class TestNotify:
    def test_notify_warn_with_result_and_params(self, mgr, monkeypatch):
        sent = []
        monkeypatch.setattr(notify_mod, "send", lambda *a, **k: sent.append((a, k)))
        result = {"freed_mb": 12.5, "removed_count": 3, "msg": "清理完成", "failed_count": 1, "hidden": "x"}
        mgr.notify("resource.cleanup", {"max_safety": "normal", "count": 3, "flag": True,
                                         "ratio": 0.5, "skip": [1, 2], "skip2": {"a": 1}},
                   result, user="admin")
        assert len(sent) == 1
        args = sent[0][0]
        assert args[0] == "⚠️ 删除操作已执行" and args[2] == "warn"
        body = args[1]
        assert "**操作**：清理资源" in body and "**发起人**：admin" in body and "**时间**：" in body
        assert "**max_safety**：normal" in body and "**count**：3" in body
        assert "**flag**：True" in body and "**ratio**：0.5" in body
        assert "skip" not in body
        assert "**释放空间**：12.5 MB" in body and "**删除条目**：3 个" in body
        assert "**结果**：清理完成" in body and "**失败**：1 个" in body

    def test_notify_levels_and_unknown_op(self, mgr, monkeypatch):
        sent = []
        monkeypatch.setattr(notify_mod, "send", lambda *a, **k: sent.append(a))
        mgr.notify("project.delete", {}, {}, user="")
        assert sent[-1][0] == "🔴 危险操作已执行" and "**发起人**：未知" in sent[-1][1]
        mgr.notify("asset.choose", None, None, user="u")
        assert sent[-1][0] == "ℹ️ 操作已执行"
        mgr.notify("unknown.op", {"a": 1}, {"freed_mb": 0, "removed_count": 0}, user="u")
        # 未知操作按 info 级处理
        assert sent[-1][0] == "ℹ️ 操作已执行" and "**a**：1" in sent[-1][1]
        assert "**释放空间**" not in sent[-1][1] and "**删除条目**" not in sent[-1][1]
        # 非 dict 结果不追加结果行
        mgr.notify("alerts.clear", {"x": 1}, "done", user="u")
        assert "**结果**" not in sent[-1][1]

    def test_notify_exception_swallowed(self, mgr, monkeypatch):
        def boom(*a, **k):
            raise RuntimeError("通知服务挂了")

        monkeypatch.setattr(notify_mod, "send", boom)
        mgr.notify("resource.cleanup", {"a": 1}, {"freed_mb": 1.0}, user="u")   # 不抛


class TestLogHistoryPendingCancel:
    def test_log_and_history(self, mgr):
        mgr.log("resource.cleanup", {"max_safety": "safe"}, {"freed_mb": 1.0, "removed_count": 1}, user="admin")
        mgr.log("project.delete", {"name": "剧A"}, "删除了", user="u2", success=False)
        mgr.log("unknown.op", {}, {"msg": "x"})
        h = mgr.history()
        assert [x["op"] for x in h] == ["unknown.op", "project.delete", "resource.cleanup"]
        last = h[2]
        assert last["name"] == "清理资源" and last["user"] == "admin" and last["success"] is True
        assert last["params"] == {"max_safety": "safe"} and last["result"]["freed_mb"] == 1.0
        assert "ts" in last
        mid = h[1]
        assert mid["name"] == "删除项目" and mid["success"] is False and mid["result"] == {"msg": "删除了"}
        first = h[0]
        assert first["name"] == "unknown.op" and first["user"] == "" and first["success"] is True
        assert mgr.history(limit=1)[0]["op"] == "unknown.op"
        assert mgr.history(limit=0) == []

    def test_history_trimmed_to_500(self, mgr):
        for i in range(505):
            mgr.log("alerts.clear", {"i": i}, {"msg": "ok"})
        assert len(mgr._history) == 500
        assert mgr._history[0]["params"] == {"i": 5}
        assert mgr._history[-1]["params"] == {"i": 504}

    def test_pending_and_cancel(self, mgr, monkeypatch):
        now = [3000.0]
        monkeypatch.setattr(danger_mod.time, "time", lambda: now[0])
        tokens = iter(["tok_abcdefgh_1", "tok_abcdefgh_2"])
        monkeypatch.setattr(danger_mod.secrets, "token_urlsafe", lambda n: next(tokens))
        r1, _ = mgr.request("snapshot.delete", {"s": 1}, user="u1")
        now[0] = 3005.0
        r2, _ = mgr.request("snapshot.restore", {"s": 2}, user="u2")
        p = mgr.pending()
        by_op = {x["op"]: x for x in p}
        assert set(by_op) == {"snapshot.delete", "snapshot.restore"}
        assert by_op["snapshot.delete"]["token"] == "tok_abcd..."
        assert by_op["snapshot.delete"]["name"] == "删除快照" and by_op["snapshot.delete"]["user"] == "u1"
        assert by_op["snapshot.delete"]["expires_in"] == danger_mod.TOKEN_TTL - 5
        assert by_op["snapshot.restore"]["expires_in"] == danger_mod.TOKEN_TTL
        # 取消
        ok, msg = mgr.cancel(r1["token"])
        assert ok is True and msg == "已取消" and r1["token"] not in mgr._pending
        ok2, msg2 = mgr.cancel(r1["token"])
        assert ok2 is False and msg2 == "不存在"
        # 过期清理
        now[0] = 3005.0 + danger_mod.TOKEN_TTL + 1
        assert mgr.pending() == [] and not mgr._pending
