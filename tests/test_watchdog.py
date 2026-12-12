# -*- coding: utf-8 -*-
"""看门狗测试：心跳写入 / 存活判断 / 超时告警 / 冷却。

为什么测：
    看门狗的价值是「服务挂了有人知道」。它自己悄悄失效最危险 ——
    没人会天天盯着心跳文件，所以行为必须由测试保证。
"""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def test_beat_writes_heartbeat(tmp_path, monkeypatch):
    from manju.core import watchdog

    hb = tmp_path / "watchdog.json"
    monkeypatch.setenv("MANJU_HEARTBEAT", str(hb))
    payload = watchdog.beat()
    assert payload and hb.exists()
    data = json.loads(hb.read_text(encoding="utf-8"))
    assert data["pid"] == payload["pid"]
    assert "jobs_running" in data


def test_status_alive_and_stale(tmp_path, monkeypatch):
    from manju.core import watchdog

    hb = tmp_path / "watchdog.json"
    monkeypatch.setenv("MANJU_HEARTBEAT", str(hb))

    watchdog.beat()
    st = watchdog.status(stale_after=120)
    assert st["alive"] is True

    # 把心跳改成 10 分钟前 → 判定不存活
    data = json.loads(hb.read_text(encoding="utf-8"))
    data["ts"] = time.time() - 600
    hb.write_text(json.dumps(data), encoding="utf-8")
    st2 = watchdog.status(stale_after=120)
    assert st2["alive"] is False
    assert st2["age"] > 500


def test_status_without_file(tmp_path, monkeypatch):
    from manju.core import watchdog

    monkeypatch.setenv("MANJU_HEARTBEAT", str(tmp_path / "none.json"))
    st = watchdog.status()
    assert st["alive"] is False
    assert "没有心跳文件" in st["reason"]


def test_check_and_alert_sends_once_then_cools_down(tmp_path, monkeypatch):
    """超时要发告警；30 分钟冷却期内不重复发（防止把飞书刷爆）。"""
    from manju.core import watchdog

    hb = tmp_path / "watchdog.json"
    monkeypatch.setenv("MANJU_HEARTBEAT", str(hb))
    hb.write_text(json.dumps({"ts": time.time() - 600, "pid": 1}), encoding="utf-8")

    sent = []

    class FakeNotify:
        @staticmethod
        def send(title, content, level="info"):
            sent.append((title, content))
            return True, "ok"

    last = tmp_path / "last_alert.json"
    r1 = watchdog.check_and_alert(stale_after=120, last_alert_path=str(last),
                                  notify_fn=FakeNotify)
    assert r1["alerted"] is True and r1["sent"] is True
    assert len(sent) == 1

    r2 = watchdog.check_and_alert(stale_after=120, last_alert_path=str(last),
                                  notify_fn=FakeNotify)
    assert r2["alerted"] is False
    assert r2["reason"] == "冷却中"
    assert len(sent) == 1


def test_check_and_alert_no_alert_when_alive(tmp_path, monkeypatch):
    from manju.core import watchdog

    hb = tmp_path / "watchdog.json"
    monkeypatch.setenv("MANJU_HEARTBEAT", str(hb))
    watchdog.beat()

    sent = []
    r = watchdog.check_and_alert(stale_after=120,
                                 last_alert_path=str(tmp_path / "a.json"),
                                 notify_fn=type("N", (), {"send": staticmethod(
                                     lambda *a, **k: sent.append(1) or (True, "ok"))}))
    assert r["ok"] is True and r["alerted"] is False
    assert sent == []


def test_start_stop_thread(tmp_path, monkeypatch):
    from manju.core import watchdog

    monkeypatch.setenv("MANJU_HEARTBEAT", str(tmp_path / "hb.json"))
    assert watchdog.start(interval=5) in (True, False)   # 幂等：可能已有线程
    time.sleep(0.3)
    watchdog.stop()                                     # 停止不应抛异常

def test_transition_no_state_first_run(tmp_path, monkeypatch):
    """第一次运行（没有状态文件）不应被误判成「刚掉线」。"""
    from manju.core import watchdog

    monkeypatch.setenv("MANJU_WATCHDOG_STATE", str(tmp_path / "st.json"))
    tr = watchdog.track_transition(False)
    assert tr["transition"] == ""
    assert tr["was_alive"] is None


def test_transition_offline_then_recovered(tmp_path, monkeypatch):
    from manju.core import watchdog

    monkeypatch.setenv("MANJU_WATCHDOG_STATE", str(tmp_path / "st.json"))
    assert watchdog.track_transition(True)["transition"] == ""
    assert watchdog.track_transition(True)["transition"] == ""
    # 掉线
    assert watchdog.track_transition(False)["transition"] == "offline"
    # 仍离线：不重复报
    assert watchdog.track_transition(False)["transition"] == ""
    # 恢复：应带出离线时长
    time.sleep(0.05)
    tr = watchdog.track_transition(True)
    assert tr["transition"] == "recovered"
    assert tr["down_seconds"] >= 0


def test_transition_state_file_written(tmp_path, monkeypatch):
    import json

    from manju.core import watchdog

    sf = tmp_path / "st.json"
    monkeypatch.setenv("MANJU_WATCHDOG_STATE", str(sf))
    watchdog.track_transition(False)
    data = json.loads(sf.read_text(encoding="utf-8"))
    assert data["alive"] is False and data["down_since"]
    watchdog.track_transition(True)
    data2 = json.loads(sf.read_text(encoding="utf-8"))
    assert data2["alive"] is True and data2["down_since"] is None


def test_check_once_reports_recovery(tmp_path, monkeypatch):
    """服务从离线恢复时，检查脚本应输出「服务已恢复」并带离线时长。"""
    import json

    sys.path.insert(0, str(ROOT / "tools" / "ops"))
    import watchdog_check

    hb = tmp_path / "hb.json"
    st = tmp_path / "st.json"
    monkeypatch.setenv("MANJU_HEARTBEAT", str(hb))
    monkeypatch.setenv("MANJU_WATCHDOG_STATE", str(st))

    # 先造一个「上次在线」的状态 + 过期心跳 → 本次检查应判定为「刚掉线」
    st.write_text(json.dumps({"alive": True, "checked_at": time.time() - 600}),
                  encoding="utf-8")
    hb.write_text(json.dumps({"ts": time.time() - 600, "pid": 1}), encoding="utf-8")
    ok1, msgs1 = watchdog_check.check_once(stale_after=120)
    assert ok1 is False
    assert any("掉线" in m for m in msgs1)

    # 心跳刷新 → 恢复
    hb.write_text(json.dumps({"ts": time.time(), "pid": 1}), encoding="utf-8")
    ok2, msgs2 = watchdog_check.check_once(stale_after=120)
    assert ok2 is True
    assert any("服务已恢复" in m for m in msgs2)
