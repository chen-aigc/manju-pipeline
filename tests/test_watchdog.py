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
