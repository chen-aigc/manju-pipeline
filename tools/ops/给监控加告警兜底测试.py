# -*- coding: utf-8 -*-
"""给告警兜底补单测：重试 / 备用渠道 / 落盘 / 补发。

这几个路径平时根本走不到（要钉钉真的挂），所以必须靠测试证明它们有效 ——
否则「有兜底」只是代码里的一段话。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\github-it-monitor\tests\test_units.py")

BLOCK = '''

class _Resp:
    def __init__(self, status_code=200):
        self.status_code = status_code


class TestAlertFallback:
    """告警三层兜底：重试 → 备用渠道 → 落盘补发。"""

    def _setup(self, m, monkeypatch, tmp_path, fail_times=99):
        """造一个「前 fail_times 次失败、之后成功」的假 webhook。"""
        monkeypatch.setattr(m, "ALERT_BACKLOG_FILE", str(tmp_path / "backlog.jsonl"))
        monkeypatch.setattr(m, "ALERT_RETRY_TIMES", 2)
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://primary/hook")
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "")
        state = {"n": 0, "urls": []}

        def fake_post(url, json=None, timeout=3):
            state["n"] += 1
            state["urls"].append(url)
            if state["n"] <= fail_times:
                raise m.requests.RequestException("conn refused")
            return _Resp(200)

        monkeypatch.setattr(m.requests, "post", fake_post)
        _reset_metrics()
        return state

    def test_主渠道重试后成功(self, monkeypatch, tmp_path):
        import app as m
        state = self._setup(m, monkeypatch, tmp_path, fail_times=1)  # 第 1 次失败，第 2 次成功
        assert m.send_webhook_alert("测试告警") is True
        assert state["n"] == 2, "应该重试一次后成功（实际调用 %d 次）" % state["n"]
        assert m.metrics_snapshot()["alerts_retried_total"] == 1

    def test_主渠道全败时走备用渠道(self, monkeypatch, tmp_path):
        import app as m
        state = self._setup(m, monkeypatch, tmp_path, fail_times=99)
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "http://fallback/hook")
        assert m.send_webhook_alert("测试告警") is True
        assert "http://fallback/hook" in state["urls"], "备用渠道没被调用"
        assert m.metrics_snapshot()["alerts_fallback_total"] == 1

    def test_两个渠道都挂时落盘(self, monkeypatch, tmp_path):
        import app as m
        self._setup(m, monkeypatch, tmp_path, fail_times=99)
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "http://fallback/hook")
        assert m.send_webhook_alert("这条会丢到盘里") is False
        files = list(tmp_path.glob("backlog.jsonl"))
        assert files, "两条渠道都失败时必须落盘，不能静默丢"
        content = files[0].read_text(encoding="utf-8")
        assert "这条会丢到盘里" in content
        assert m.metrics_snapshot()["alerts_dropped_total"] == 1

    def test_补发成功后清空队列(self, monkeypatch, tmp_path):
        import app as m
        backlog = tmp_path / "backlog.jsonl"
        backlog.write_text(
            '{"ts": 1, "text": "旧告警1"}\\n{"ts": 2, "text": "旧告警2"}\\n',
            encoding="utf-8")
        monkeypatch.setattr(m, "ALERT_BACKLOG_FILE", str(backlog))
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://primary/hook")
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "")
        monkeypatch.setattr(m.requests, "post", lambda *a, **k: _Resp(200))
        _reset_metrics()

        sent = m.retry_backlog()
        assert sent == 2, "两条都要补发成功"
        assert not backlog.exists(), "全部补发成功后队列文件应删除"

    def test_补发仍失败时保留队列(self, monkeypatch, tmp_path):
        import app as m
        backlog = tmp_path / "backlog.jsonl"
        backlog.write_text('{"ts": 1, "text": "还没发出去的告警"}\\n', encoding="utf-8")
        monkeypatch.setattr(m, "ALERT_BACKLOG_FILE", str(backlog))
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://primary/hook")
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "")

        def boom(*a, **k):
            raise m.requests.RequestException("still down")
        monkeypatch.setattr(m.requests, "post", boom)
        _reset_metrics()

        assert m.retry_backlog() == 0
        assert backlog.exists(), "没发出去就不能删"
        assert "还没发出去的告警" in backlog.read_text(encoding="utf-8")

    def test_补发时坏行不会卡住整个队列(self, monkeypatch, tmp_path):
        """一行坏了（比如写文件时断电）不能把后面所有告警都堵死。"""
        import app as m
        backlog = tmp_path / "backlog.jsonl"
        backlog.write_text('not-a-json\\n{"ts": 3, "text": "好的一条"}\\n',
                           encoding="utf-8")
        monkeypatch.setattr(m, "ALERT_BACKLOG_FILE", str(backlog))
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://primary/hook")
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "")
        monkeypatch.setattr(m.requests, "post", lambda *a, **k: _Resp(200))
        _reset_metrics()

        assert m.retry_backlog() == 1, "好的一行仍应补发"
        assert not backlog.exists()
'''

if __name__ == "__main__":
    t = TEST.read_text(encoding="utf-8")
    if "TestAlertFallback" in t:
        print("  已存在，跳过")
        sys.exit(0)
    TEST.write_text(t.rstrip("\n") + "\n" + BLOCK, encoding="utf-8")
    print("  ✅ 追加 6 条告警兜底用例（重试/备用/落盘/补发/坏行）")
