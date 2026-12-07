# -*- coding: utf-8 -*-
"""给 D5（巡检锁）/ D8（连接复用）/ D6（告警冷却+恢复通知）补单测。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\github-it-monitor\tests\test_units.py")

BLOCK = '''

# --------------------------------------------------------------------------
# D5 巡检锁 / D8 连接复用 / D6 告警冷却与恢复（2026-12-06）
# --------------------------------------------------------------------------
class _LockCursor(_FakeCursor):
    """能回答 GET_LOCK 的假 cursor（lock_ok 控制抢锁结果）。"""

    def __init__(self, rows=None, lock_ok=1, log=None):
        super().__init__(rows)
        self.lock_ok = lock_ok
        self.log = log if log is not None else []

    def fetchone(self):
        sql = self.executed[-1][0] if self.executed else ""
        if "GET_LOCK" in sql:
            return (self.lock_ok,)
        if "RELEASE_LOCK" in sql:
            return (1,)
        return self.rows[0] if self.rows else None


class _LockConn:
    def __init__(self, rows=None, lock_ok=1):
        self.rows = rows or []
        self.lock_ok = lock_ok
        self.committed = False
        self.closed = False

    def cursor(self, *a, **kw):
        return _LockCursor(self.rows, self.lock_ok)

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


class TestScanLock:
    def test_拿不到锁就跳过本轮(self, monkeypatch):
        import app as m
        _reset_metrics()
        conn = _LockConn(rows=[], lock_ok=0)     # 另一个实例持有锁
        monkeypatch.setattr(m, "get_db_connection", lambda: conn)
        sent = []
        monkeypatch.setattr(m, "send_webhook_alert", lambda msg, prefix="": sent.append(msg))

        m.run_ping_scan()

        assert m.metrics_snapshot()["scan_skipped_total"] == 1
        assert sent == [], "另一个实例在巡检，本实例不该告警"
        assert m.metrics_snapshot()["last_scan_ts"] == 0, "跳过的轮次不更新时间戳"

    def test_拿到锁正常巡检并释放(self, monkeypatch):
        import app as m
        _reset_metrics()
        devices = [{"id": 1, "device_type": "ip", "device_name": "A",
                    "ip_address": "10.0.0.2", "port": 80, "status": "在线"}]
        conn = _LockConn(rows=devices, lock_ok=1)
        monkeypatch.setattr(m, "get_db_connection", lambda: conn)
        monkeypatch.setattr(m, "probe_device", lambda d: (d["id"], "在线"))
        monkeypatch.setattr(m, "send_webhook_alert", lambda msg, prefix="": True)

        m.run_ping_scan()

        assert m.metrics_snapshot()["scan_skipped_total"] == 0
        assert m.metrics_snapshot()["last_scan_ts"] > 0


class TestAlertCooldown:
    def _setup(self, m, monkeypatch, old_status="在线", new_status="离线"):
        _reset_metrics()
        m._alert_state.clear()
        devices = [{"id": 7, "device_type": "ip", "device_name": "交换机X",
                    "ip_address": "10.0.0.9", "port": 80, "status": old_status}]
        conn = _LockConn(rows=devices)
        monkeypatch.setattr(m, "get_db_connection", lambda: conn)
        monkeypatch.setattr(m, "probe_device", lambda d: (d["id"], new_status))
        sent = []
        monkeypatch.setattr(m, "send_webhook_alert",
                            lambda msg, prefix="": sent.append((prefix, msg)) or True)
        return sent

    def test_冷却期内不重复推离线(self, monkeypatch):
        import app as m
        sent = self._setup(m, monkeypatch)
        m.run_ping_scan()          # 第一次：推
        m.run_ping_scan()          # 第二次：同设备仍在「离线→离线」之外？
        # 第二次设备状态已是离线（上轮写库），所以是「离线→离线」不触发；
        # 这里改成手动构造「又变回在线再掉线」，验证冷却
        m._alert_state[7] = __import__("time").time()
        devices = [{"id": 7, "device_type": "ip", "device_name": "交换机X",
                    "ip_address": "10.0.0.9", "port": 80, "status": "在线"}]
        monkeypatch.setattr(m, "get_db_connection", lambda: _LockConn(rows=devices))
        m.run_ping_scan()
        assert len(sent) == 1, "冷却期内不应再推（实际 %d 条）" % len(sent)
        assert m.metrics_snapshot()["alerts_suppressed_total"] >= 1

    def test_离线转在线推恢复通知(self, monkeypatch):
        import app as m
        sent = self._setup(m, monkeypatch, old_status="离线", new_status="在线")
        m.run_ping_scan()
        assert len(sent) == 1
        prefix, msg = sent[0]
        assert "恢复" in prefix and "已恢复在线" in msg


class TestPooledConnection:
    def test_close_是归还不是断开(self):
        """D8：调用方都写 conn.close()，这里必须变成「还回线程本地」。"""
        import app as m

        class _Raw:
            def __init__(self):
                self.closed = False
                self.pings = 0
                self.commits = 0

            def cursor(self, *a, **k):
                return "cursor"

            def commit(self):
                self.commits += 1

            def rollback(self):
                pass

            def ping(self, reconnect=True):
                self.pings += 1

            def close(self):
                self.closed = True

        raw = _Raw()
        conn = m._PooledConnection(raw)
        conn.close()
        assert raw.closed is False, "close() 不能真断连接，否则等于没复用"

    def test_ping_失败会重建连接(self, monkeypatch):
        import app as m

        class _Dead:
            def ping(self, reconnect=True):
                raise RuntimeError("server gone")

            def close(self):
                pass

        class _New:
            def __init__(self):
                self.ping_calls = 0

            def ping(self, reconnect=True):
                self.ping_calls += 1

            def close(self):
                pass

        new = _New()
        monkeypatch.setattr(m, "_DB_LOCAL", type("T", (), {"conn": _Dead()})())
        monkeypatch.setattr(m.pymysql, "connect", lambda **kw: new)
        _reset_metrics()

        conn = m.get_db_connection()
        assert conn.raw is new, "死连接应被替换成新连接"
        assert m.metrics_snapshot()["db_reconnects_total"] == 1
'''

if __name__ == "__main__":
    t = TEST.read_text(encoding="utf-8")
    if "TestScanLock" in t:
        print("  已存在，跳过")
        sys.exit(0)
    TEST.write_text(t.rstrip("\n") + "\n" + BLOCK, encoding="utf-8")
    print("  ✅ 追加 D5/D8/D6 用例")
