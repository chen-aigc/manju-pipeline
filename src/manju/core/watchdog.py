# -*- coding: utf-8 -*-
"""服务看门狗：心跳文件 + 卡死/掉线检测。

为什么要这个（团队协作最后一块）：
    审计告诉你「谁改了什么」，归属告诉你「谁的任务」，但**出事时得有人知道**。
    进程挂了、线程卡死、磁盘满了 —— 没人盯着就是第二天上班才发现昨晚白跑。

设计取舍：
    · 进程内线程只负责**写心跳**，不负责判断「自己死了」（死了就写不了）。
      判断交给外部脚本 tools/ops/监控看门狗.py（可以是计划任务/另一台机器）。
    · 心跳文件很小（几个字段），30 秒一次，原子写，杀进程不会留半截文件。
    · 走 notify 发飞书；没配飞书就只写日志，不报错 —— 不能因为没配通知就崩。
"""
import json
import os
import threading
import time
from pathlib import Path


def _root() -> Path:
    return Path(os.environ.get("MANJU_ROOT") or Path(__file__).resolve().parents[3])


def heartbeat_path() -> Path:
    env = os.environ.get("MANJU_HEARTBEAT")
    return Path(env) if env else _root() / "logs" / "watchdog.json"


_state = {"thread": None, "stop": None, "started": 0.0, "beats": 0}
_LOCK = threading.Lock()


def beat(extra=None):
    """写一次心跳（原子写：临时文件 + replace）。"""
    path = heartbeat_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "ts": round(time.time(), 3),
            "pid": os.getpid(),
            "beats": _state["beats"],
            "jobs_running": 0,
        }
        try:
            from .runtime import runtime

            payload["jobs_running"] = len(runtime.running_jobs())
        except Exception:  # noqa: BLE001
            pass
        if extra:
            payload.update(extra)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        _state["beats"] += 1
        return payload
    except Exception:  # noqa: BLE001
        return None


def start(interval=30):
    """启动后台心跳线程（幂等；server 启动时调用一次）。"""
    with _LOCK:
        if _state["thread"] is not None and _state["thread"].is_alive():
            return False
        stop_evt = threading.Event()
        _state["stop"] = stop_evt
        _state["started"] = time.time()

        def loop():
            while not stop_evt.is_set():
                beat()
                stop_evt.wait(max(5, int(interval)))

        th = threading.Thread(target=loop, name="manju-watchdog", daemon=True)
        _state["thread"] = th
        th.start()
        return True


def stop():
    with _LOCK:
        evt = _state["stop"]
        if evt is not None:
            evt.set()
        _state["thread"] = None
    return True


def read_heartbeat(path=None):
    """读心跳文件（没有/损坏返回 None）。"""
    p = Path(path) if path else heartbeat_path()
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def status(stale_after=120):
    """心跳状态：给 /api/health 或监控脚本用。"""
    hb = read_heartbeat()
    now = time.time()
    if not hb:
        return {"alive": False, "reason": "没有心跳文件", "age": None}
    age = round(now - float(hb.get("ts") or 0), 1)
    alive = age <= stale_after
    return {
        "alive": alive,
        # 过期时也给一个人话原因（监控脚本原来会打印 None，看着像 bug）
        "reason": "" if alive else "心跳过期（%s 秒前）" % int(age),
        "age": age,
        "stale_after": stale_after,
        "pid": hb.get("pid"),
        "jobs_running": hb.get("jobs_running", 0),
        "ts": hb.get("ts"),
    }


def state_path() -> Path:
    """状态文件：记录「上次检查时服务是死是活」，用于判断离线/恢复的跳变。"""
    env = os.environ.get("MANJU_WATCHDOG_STATE")
    return Path(env) if env else _root() / "logs" / "watchdog_state.json"


def track_transition(alive, path=None):
    """记录并返回状态跳变：offline（刚掉线）/ recovered（刚恢复）/ ""（没变）。

    为什么要单独做这个：
        原来只报「离线」不报「恢复」—— 服务重启后没人知道什么时候好的，
        也统计不出「这次挂了多久」。有跳变检测后日志会自动出现：
            服务心跳超时 → 服务恢复（已离线 300 秒）
        首次运行（没有状态文件）不会被误判成「刚离线」。
    """
    p = Path(path) if path else state_path()
    now = time.time()
    prev = None
    try:
        if p.exists():
            prev = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        prev = None

    transition = ""
    down_seconds = 0
    if prev is not None:
        was_alive = bool(prev.get("alive"))
        if was_alive and not alive:
            transition = "offline"
        elif (not was_alive) and alive:
            transition = "recovered"
            down_since = float(prev.get("down_since") or prev.get("checked_at") or now)
            down_seconds = max(0, int(now - down_since))

    # 掉线时记住开始时间；在线时清空
    if alive:
        down_since = None
    else:
        down_since = float((prev or {}).get("down_since") or now)

    state = {
        "alive": bool(alive),
        "checked_at": round(now, 3),
        "down_since": down_since,
    }
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:  # noqa: BLE001
        pass

    return {"transition": transition, "down_seconds": down_seconds,
            "was_alive": (prev or {}).get("alive") if prev else None}


def check_and_alert(stale_after=180, last_alert_path=None, notify_fn=None):
    """检查心跳是否超时；超时就发飞书告警（带 30 分钟冷却）。

    这个函数是给**外部**调用的（计划任务/另一台机器）：
    进程自己死了是没法给自己报警的。
    """
    st = status(stale_after)
    if st["alive"]:
        return {"ok": True, "alerted": False, "status": st}

    # 冷却：同一类告警 30 分钟内只发一次
    cooldown = 1800
    lp = Path(last_alert_path) if last_alert_path else (_root() / "logs" / "watchdog_last_alert.json")
    now = time.time()
    try:
        last = float(json.loads(lp.read_text(encoding="utf-8")).get("ts") or 0)
    except Exception:  # noqa: BLE001
        last = 0.0
    if now - last < cooldown:
        return {"ok": False, "alerted": False, "reason": "冷却中", "status": st}

    text = "服务心跳超时：%s 秒没有心跳（阈值 %s 秒），进程可能已退出或卡死。" % (
        st.get("age"), stale_after)
    if notify_fn is None:
        try:
            from .. import notify as notify_fn  # type: ignore[assignment]
        except Exception:  # noqa: BLE001
            notify_fn = None
    sent = False
    if notify_fn is not None:
        try:
            sent, _msg = notify_fn.send("🔴 漫剧管线服务离线", text, "error")
        except Exception:  # noqa: BLE001
            sent = False
    try:
        lp.parent.mkdir(parents=True, exist_ok=True)
        lp.write_text(json.dumps({"ts": now, "status": st}, ensure_ascii=False),
                      encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": False, "alerted": True, "sent": sent, "status": st, "text": text}
