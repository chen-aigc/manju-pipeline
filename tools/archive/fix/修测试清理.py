# -*- coding: utf-8 -*-
"""让安全测试自动清理它产生的垃圾。

问题：
    submit_and_cancel 只做了「创建后立即取消」，但取消只是把状态改成
    cancelled —— 任务记录还在 _jobs.json 里，项目目录也建出来了。
    每跑一次安全测试就多一条 cancelled 任务 + 一个空目录，
    跑十次就有十条垃圾，把任务列表和项目列表都污染了。

修法：
    1. 测试用固定的项目名 __sec_test__（不叫 X，一眼能看出是测试）
    2. 在 main() 的 finally 里统一清理：
       · 从 _jobs.json 删掉这个项目的任务
       · 删掉 projects/__sec_test__ 目录
    3. 清理直接操作文件（服务端的删除接口要确认 token，测试里拿不到）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\tools\安全测试.py")
t = P.read_text(encoding="utf-8")
n = 0

# ---------- 1. 加清理函数 ----------
ANCHOR = "def submit_and_cancel(payload, token):"
CLEANER = '''# 测试用的项目名。用固定名字而不是 "X"：
#   一是清理时好定位，二是一眼能看出这是测试产生的。
SEC_TEST_PROJECT = "__sec_test__"


def cleanup_test_leftovers():
    """清掉安全测试自己留下的东西。

    为什么需要：
        测「越权提交任务」必须真发请求，任务会真的建出来。
        虽然创建后立刻 cancel 了，但取消只是改状态——
        任务记录还在 _jobs.json 里，项目目录也建出来了。
        跑十次就十条 cancelled 任务 + 十个空目录，把用户的数据搞乱。
    """
    import json
    import shutil
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    removed_jobs = 0
    removed_dir = False

    # 1. 从 _jobs.json 删掉测试项目的任务
    jf = root / "projects" / "_jobs.json"
    if jf.exists():
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            is_list = isinstance(data, list)
            jobs = data if is_list else data.get("jobs", [])
            kept = [j for j in jobs
                    if (j.get("project") or "") != SEC_TEST_PROJECT]
            removed_jobs = len(jobs) - len(kept)
            if removed_jobs:
                if is_list:
                    data = kept
                else:
                    data["jobs"] = kept
                jf.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                              encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            print("  [清理] 任务记录清理失败: %r" % exc)

    # 2. 删掉测试项目目录
    d = root / "projects" / SEC_TEST_PROJECT
    if d.exists():
        try:
            shutil.rmtree(str(d))
            removed_dir = True
        except Exception as exc:  # noqa: BLE001
            print("  [清理] 目录清理失败: %r" % exc)

    if removed_jobs or removed_dir:
        print("  [清理] 移除 %d 条测试任务%s"
              % (removed_jobs, "、1 个测试项目目录" if removed_dir else ""))
    return removed_jobs, removed_dir


def submit_and_cancel(payload, token):'''

if "SEC_TEST_PROJECT" in t:
    print("  ⏭ 已有清理函数")
elif ANCHOR in t:
    t = t.replace(ANCHOR, CLEANER, 1)
    n += 1
    print("  ✅ 加 cleanup_test_leftovers()")
else:
    print("  ❌ 没找到 submit_and_cancel")

# ---------- 2. submit_and_cancel 里强制用测试项目名 ----------
OLD2 = '''    p = dict(payload)
    p.setdefault("target_shots", 1)'''
NEW2 = '''    p = dict(payload)
    p.setdefault("target_shots", 1)
    # 强制用测试项目名：即使调用方传了真实项目，也不会污染真实数据
    if p.get("project") not in (None, ""):
        p["project"] = SEC_TEST_PROJECT'''
if OLD2 in t and 'p["project"] = SEC_TEST_PROJECT' not in t:
    t = t.replace(OLD2, NEW2, 1)
    n += 1
    print("  ✅ submit_and_cancel 强制用测试项目名")
else:
    print("  ⏭ 已强制")

# ---------- 3. main() 的 finally 里调清理 ----------
OLD3 = '''    finally:
        # ---- 恢复原始鉴权状态（无论测试成功失败都要执行）----'''
NEW3 = '''    finally:
        # ---- 清理测试产生的任务和目录（放最前，保证一定会执行）----
        try:
            cleanup_test_leftovers()
        except Exception as exc:  # noqa: BLE001
            print("  [清理] 失败: %r" % exc)

        # ---- 恢复原始鉴权状态（无论测试成功失败都要执行）----'''
if OLD3 in t and "cleanup_test_leftovers()\n        except" not in t:
    t = t.replace(OLD3, NEW3, 1)
    n += 1
    print("  ✅ main() finally 里调清理")
else:
    print("  ⏭ finally 已调清理")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)
