# -*- coding: utf-8 -*-
"""给 it-monitor 的单测补上「指标与自监控」的用例。

覆盖：
    metrics_text      格式正确（HELP/TYPE/值）、关键指标都在
    scan_is_stale     没跑过 → 停摆；刚跑过 → 正常；超时 → 停摆
    run_ping_scan     埋点：scan_total、设备在线/离线、last_scan_ts
    send_webhook_alert 成功/失败分别计数，且返回 bool（原来吞异常无返回值）
    _metrics_allowed  本机放行；外部无 token 拒绝；外部带正确 token 放行
    self_check        停摆告警一次、不重复；恢复时推恢复通知
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\github-it-monitor\tests\test_units.py")

BLOCK = '''

# --------------------------------------------------------------------------
# 指标与自监控（2026-12-06 加）
# --------------------------------------------------------------------------
def _reset_metrics():
    import app as m
    with m._METRICS_LOCK:
        for k in list(m._METRICS):
            m._METRICS[k] = 0 if isinstance(m._METRICS[k], int) else 0.0


class TestMetricsText:
    def test_格式是_Prometheus_文本(self):
        import app as m
        _reset_metrics()
        text = m.metrics_text()
        assert "# HELP it_monitor_scan_total" in text
        assert "# TYPE it_monitor_scan_total counter" in text
        assert text.endswith("\\n"), "最后要有换行，否则 Prometheus 解析可能少一条"

    def test_关键指标都在(self):
        import app as m
        _reset_metrics()
        text = m.metrics_text()
        for name in ("it_monitor_scan_total",
                     "it_monitor_scan_errors_total",
                     "it_monitor_scan_duration_seconds",
                     "it_monitor_last_scan_timestamp_seconds",
                     "it_monitor_scan_stale",
                     "it_monitor_devices",
                     "it_monitor_alerts_total",
                     "it_monitor_ai_diagnoses_total",
                     "it_monitor_uptime_seconds"):
            assert name in text, "缺指标：%s" % name

    def test_设备指标带_status_标签(self):
        import app as m
        _reset_metrics()
        text = m.metrics_text()
        assert 'it_monitor_devices{status="online"} 0' in text
        assert 'it_monitor_devices{status="offline"} 0' in text


class TestScanIsStale:
    def test_从没巡检过算停摆(self):
        import app as m
        _reset_metrics()
        stale, age = m.scan_is_stale()
        assert stale is True
        assert age == float("inf")

    def test_刚巡检过不算停摆(self):
        import app as m
        import time as _t
        _reset_metrics()
        m.metric_set("last_scan_ts", _t.time())
        stale, age = m.scan_is_stale()
        assert stale is False and age < 5

    def test_超过阈值算停摆(self):
        import app as m
        import time as _t
        _reset_metrics()
        m.metric_set("last_scan_ts", _t.time() - (m.SCAN_STALE_SECONDS + 60))
        stale, age = m.scan_is_stale()
        assert stale is True and age > m.SCAN_STALE_SECONDS


class TestScanMetrics:
    def test_巡检会更新指标(self, monkeypatch):
        import app as m
        _reset_metrics()
        devices = [
            {"id": 1, "device_type": "ip", "device_name": "A",
             "ip_address": "10.0.0.2", "port": 80, "status": "在线"},
            {"id": 2, "device_type": "ip", "device_name": "B",
             "ip_address": "10.0.0.3", "port": 80, "status": "在线"},
        ]
        monkeypatch.setattr(m, "get_db_connection", lambda: _FakeConn(devices))
        monkeypatch.setattr(m, "probe_device", lambda d: (d["id"], "在线" if d["id"] == 1 else "离线"))
        monkeypatch.setattr(m, "send_webhook_alert", lambda msg, prefix="": True)

        m.run_ping_scan()
        snap = m.metrics_snapshot()
        assert snap["scan_total"] == 1
        assert snap["devices_online"] == 1
        assert snap["devices_offline"] == 1
        assert snap["last_scan_ts"] > 0
        assert snap["scan_duration_seconds"] >= 0

    def test_数据库挂掉时错误计数加一(self, monkeypatch):
        import app as m
        _reset_metrics()

        def boom():
            raise RuntimeError("db down")
        monkeypatch.setattr(m, "get_db_connection", boom)
        m.run_ping_scan()
        assert m.metrics_snapshot()["scan_errors_total"] == 1


class TestAlertMetrics:
    def test_没配_webhook_时计失败并返回_False(self, monkeypatch):
        import app as m
        _reset_metrics()
        monkeypatch.setattr(m, "WEBHOOK_URL", "")
        assert m.send_webhook_alert("测试") is False
        assert m.metrics_snapshot()["alerts_failed_total"] == 1

    def test_发送成功计成功并返回_True(self, monkeypatch):
        import app as m
        _reset_metrics()
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://127.0.0.1:9/hook")

        class _Resp:
            status_code = 200
        monkeypatch.setattr(m.requests, "post", lambda *a, **k: _Resp())
        assert m.send_webhook_alert("测试") is True
        assert m.metrics_snapshot()["alerts_sent_total"] == 1

    def test_发送失败计失败并返回_False(self, monkeypatch):
        import app as m
        _reset_metrics()
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://127.0.0.1:9/hook")

        def boom(*a, **k):
            raise m.requests.RequestException("conn refused")
        monkeypatch.setattr(m.requests, "post", boom)
        assert m.send_webhook_alert("测试") is False
        assert m.metrics_snapshot()["alerts_failed_total"] == 1


class TestMetricsAccess:
    def test_本机可以访问(self):
        import app as m
        c = m.app.test_client()
        r = c.get("/metrics")
        assert r.status_code == 200
        assert "it_monitor_scan_total" in r.get_data(as_text=True)

    def test_外部无令牌被拒(self):
        import app as m
        c = m.app.test_client()
        r = c.get("/metrics", environ_base={"REMOTE_ADDR": "203.0.113.9"})
        assert r.status_code == 403

    def test_外部带正确令牌放行(self, monkeypatch):
        import app as m
        monkeypatch.setattr(m, "METRICS_TOKEN", "s3cret")
        c = m.app.test_client()
        r = c.get("/metrics", environ_base={"REMOTE_ADDR": "203.0.113.9"},
                  headers={"X-Metrics-Token": "s3cret"})
        assert r.status_code == 200


class TestSelfCheck:
    def _fresh(self, m, monkeypatch):
        import time as _t
        m.metric_set("last_scan_ts", _t.time())
        m._self_check_state["stale"] = None

    def test_巡检正常时不告警(self, monkeypatch):
        import app as m
        _reset_metrics()
        self._fresh(m, monkeypatch)
        sent = []
        monkeypatch.setattr(m, "send_webhook_alert", lambda msg, prefix="": sent.append(msg) or True)
        m.self_check()
        assert sent == []

    def test_停摆时告警一次且不重复(self, monkeypatch):
        import app as m
        import time as _t
        _reset_metrics()
        m.metric_set("last_scan_ts", _t.time() - (m.SCAN_STALE_SECONDS + 60))
        m._self_check_state["stale"] = None
        sent = []
        monkeypatch.setattr(m, "send_webhook_alert", lambda msg, prefix="": sent.append(msg) or True)

        m.self_check()
        m.self_check()   # 第二次同一状态，不该再发
        assert len(sent) == 1, "同一状态重复告警会刷屏"
        assert "停摆" in sent[0] or "未巡检" in sent[0]

    def test_恢复时推恢复通知(self, monkeypatch):
        import app as m
        import time as _t
        _reset_metrics()
        m.metric_set("last_scan_ts", _t.time())
        m._self_check_state["stale"] = True    # 假装上次是停摆状态
        sent = []
        monkeypatch.setattr(m, "send_webhook_alert", lambda msg, prefix="": sent.append(prefix + msg) or True)
        m.self_check()
        assert len(sent) == 1
        assert "恢复" in sent[0]
'''

if __name__ == "__main__":
    t = TEST.read_text(encoding="utf-8")
    if "TestMetricsText" in t:
        print("  已有指标测试，跳过")
        sys.exit(0)
    TEST.write_text(t.rstrip("\n") + "\n" + BLOCK, encoding="utf-8")
    print("  ✅ test_units.py 追加指标与自监控用例（%d 行）"
          % len(TEST.read_text(encoding="utf-8").split("\n")))
