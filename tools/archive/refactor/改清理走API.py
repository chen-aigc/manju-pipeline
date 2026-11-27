# -*- coding: utf-8 -*-
"""把安全测试的清理改成走 API（而不是直接改 _jobs.json）。

原因：
    服务在跑时 JobManager 把任务存在内存里，直接改文件会被
    下一次 _save() 覆盖回去。之前实测：文件里删掉了，
    界面上那个 __sec_test__ 任务还在。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\tools\安全测试.py")
t = P.read_text(encoding="utf-8")

# 定位旧的 cleanup_test_leftovers 函数体
start = t.find("def cleanup_test_leftovers():")
if start < 0:
    print("❌ 没找到 cleanup_test_leftovers")
    sys.exit(1)

nxt = t.find("\ndef ", start + 10)
if nxt < 0:
    nxt = len(t)
old_func = t[start:nxt]

NEW_FUNC = '''def cleanup_test_leftovers(token=None):
    """清掉安全测试自己留下的东西。

    为什么优先走 API 而不是直接改 _jobs.json：
        服务在跑的时候，JobManager 把任务存在内存里。
        直接改文件会被它下一次 _save() 覆盖回去 ——
        实测过：文件里删掉了，界面上那个 __sec_test__ 任务还在。

        所以优先调 DELETE /api/jobs/{id}，让它自己删内存 + 落盘。
        接口不可用（服务没跑 / 没 token）才退回直接改文件。
    """
    import json
    import shutil
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    removed_jobs = 0
    removed_dir = False

    # ---- 1. 优先走 API ----
    api_ok = False
    if token:
        try:
            st, body = http("GET", "/api/jobs?limit=200", token=token)
            if st == 200:
                try:
                    parsed = json.loads(body)
                except Exception:  # noqa: BLE001
                    parsed = []
                jobs = (parsed if isinstance(parsed, list)
                        else (parsed.get("jobs") or []))
                targets = [j for j in jobs
                           if str(j.get("project") or "").startswith("__")]
                for j in targets:
                    jid = j.get("id")
                    if not jid:
                        continue
                    # 先取消（如果还在跑），再删
                    if j.get("status") in ("queued", "running", "pending"):
                        http("POST", "/api/jobs/%s/cancel" % jid, token=token)
                    st2, _ = http("DELETE", "/api/jobs/%s" % jid, token=token)
                    if st2 in (200, 204, 404, 409):
                        removed_jobs += 1
                api_ok = True
        except Exception as exc:  # noqa: BLE001
            print("  [清理] API 删除失败，退回改文件: %r" % exc)

    # ---- 2. 退回：直接改文件 ----
    if not api_ok:
        jf = root / "projects" / "_jobs.json"
        if jf.exists():
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
                is_list = isinstance(data, list)
                jobs = data if is_list else (data.get("jobs") or [])
                kept = [j for j in jobs
                        if not str(j.get("project") or "").startswith("__")]
                removed_jobs = len(jobs) - len(kept)
                if removed_jobs:
                    if is_list:
                        data = kept
                    else:
                        data["jobs"] = kept
                    jf.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                print("  [清理] 任务记录清理失败: %r" % exc)

    # ---- 3. 删测试项目目录 ----
    try:
        for d in (root / "projects").glob("__*"):
            if d.is_dir():
                try:
                    shutil.rmtree(str(d))
                    removed_dir = True
                except Exception as exc:  # noqa: BLE001
                    print("  [清理] 目录清理失败 %s: %r" % (d.name, exc))
    except Exception:  # noqa: BLE001
        pass

    if removed_jobs or removed_dir:
        print("  [清理] 移除 %d 条测试任务%s"
              % (removed_jobs, "、测试项目目录" if removed_dir else ""))
    return removed_jobs, removed_dir


'''

t = t[:start] + NEW_FUNC + t[nxt:]

# 调用处传 token
OLD_CALL = "        try:\n            cleanup_test_leftovers()"
NEW_CALL = "        try:\n            cleanup_test_leftovers(token=tok_admin if 'tok_admin' in dir() else None)"
if OLD_CALL in t:
    t = t.replace(OLD_CALL, NEW_CALL, 1)
    print("  ✅ 调用处传 token")
else:
    print("  ⚠️ 调用处没匹配到，手动检查")

P.write_text(t, encoding="utf-8")
print("  ✅ cleanup_test_leftovers 已替换")

# 校验语法
import py_compile
try:
    py_compile.compile(str(P), doraise=True)
    print("  ✅ 语法通过")
except Exception as exc:  # noqa: BLE001
    print("  ❌ 语法错误:", exc)
