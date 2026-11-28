# -*- coding: utf-8 -*-
"""任务队列：轻量实现，不依赖 Redis。线程池 + 磁盘持久化状态。

为什么要它：
    生成一集要跑图、配音、合成，十几分钟。如果同步等，网页会卡死。
    这里改成「提交即返回任务 ID」，前端轮询进度。

设计：
    · 内存里维护 task_id -> {status, progress, stage, error}
    · 状态同时写 projects/<项目>/tasks/<task_id>.json，进程重启可查
    · 同一项目同一时间只允许一个任务在跑（避免抢显卡）
"""
import json
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config

_executor = ThreadPoolExecutor(max_workers=1)   # 只有一块 3060，串行跑
_lock = threading.Lock()
_tasks = {}
_project_busy = {}   # project -> task_id


def _task_path(project, task_id, base=None):
    """任务落盘路径。

    ⚠️ 这里改过一个 bug（2026-11-28）：
        原来签名只有 (project, task_id)，路径每次调用时现算
        `Path(config.PROJECTS_DIR) / project / ...`。

        问题在于：submit() 只是把任务丢进线程池，真正干活和最后几次
        update()/persist() 都发生在**线程里**，而且可能在
        submit() 返回很久之后。这期间如果 config.PROJECTS_DIR 变了
        （测试里 monkeypatch 拆除、运行时切目录），后写入的进度就会
        落到另一个目录去。

        实际表现：跑一次 pytest，真实 projects/ 下就多出
        `测试项目/tasks/<id>.json`，内容是 status=failed ——
        因为线程在 fixture 拆掉之后才写失败状态，此时 config 已指回真实目录。

        修法：submit() 时把当时的基准目录解析成字符串存进任务记录，
        之后所有落盘都用这个固定值，不再看 config。
    """
    if base:
        return Path(base) / project / "tasks" / (f"{task_id}.json")
    return Path(config.PROJECTS_DIR) / project / "tasks" / (f"{task_id}.json")


def _public(task):
    """去掉 _base 这类内部字段，避免写进 json / 返回给前端。"""
    return {k: v for k, v in task.items() if not k.startswith("_")}


def _persist(task):
    try:
        p = _task_path(task["project"], task["id"], task.get("_base"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(_public(task), ensure_ascii=False, indent=2),
                     encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def submit(project, fn, *args, **kwargs):
    """提交任务，立即返回 task_id。fn 里可以调 update()。"""
    with _lock:
        busy = _project_busy.get(project)
        if busy and _tasks.get(busy, {}).get("status") in ("queued", "running"):
            raise RuntimeError(f"该项目已有任务在跑：{busy}")

        task_id = uuid.uuid4().hex[:12]
        task = {
            "id": task_id,
            "project": project,
            "status": "queued",
            "stage": "排队中",
            "progress": 0,
            "error": "",
            "result": "",
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "updated_at": "",
            # 提交时刻的 projects 根目录，之后落盘只用它（见 _task_path 注释）
            "_base": str(config.PROJECTS_DIR),
        }
        _tasks[task_id] = task
        _project_busy[project] = task_id
        _persist(task)

    def wrapper():
        update(task_id, status="running", stage="开始")
        try:
            result = fn(task_id, *args, **kwargs)
            update(task_id, status="success", stage="完成", progress=100,
                   result=str(result) if result else "")
        except Exception as exc:  # noqa: BLE001
            tb = traceback.format_exc()
            update(task_id, status="failed", stage="失败",
                   error="%s\n%s" % (exc, tb[-1500:]))
        finally:
            with _lock:
                if _project_busy.get(project) == task_id:
                    _project_busy.pop(project, None)

    _executor.submit(wrapper)
    return task_id


def update(task_id, **fields):
    with _lock:
        t = _tasks.get(task_id)
        if not t:
            return
        t.update(fields)
        t["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        snapshot = dict(t)
    _persist(snapshot)


def stage(task_id, name, progress=None):
    """更新阶段与进度，供流水线内部调用。"""
    fields = {"stage": name}
    if progress is not None:
        fields["progress"] = int(progress)
    update(task_id, **fields)


def get(task_id):
    with _lock:
        t = _tasks.get(task_id)
        if t:
            return _public(t)
    # 内存没有就去磁盘找
    root = Path(config.PROJECTS_DIR)
    if root.exists():
        for f in root.glob(f"*/tasks/{task_id}.json"):
            try:
                return json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
    return None


def list_tasks(project=None, limit=50):
    out = []
    with _lock:
        for t in _tasks.values():
            if project and t["project"] != project:
                continue
            out.append(_public(t))
    # 补上磁盘里的历史
    root = Path(config.PROJECTS_DIR)
    if root.exists():
        seen = {t["id"] for t in out}
        for f in root.glob("*/tasks/*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if d.get("id") in seen:
                continue
            if project and d.get("project") != project:
                continue
            out.append(d)

    out.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return out[:limit]


def is_busy(project):
    with _lock:
        tid = _project_busy.get(project)
        return bool(tid and _tasks.get(tid, {}).get("status") in ("queued", "running"))
