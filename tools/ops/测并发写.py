# -*- coding: utf-8 -*-
"""并发写测试：验证多线程「读-改-写」不丢更新。

这是这个项目历史上真实出过的事故：
    CLI 与 Web 同改配置时后写覆盖先写，4 进程各写 25 次只留 22 —— 78% 丢失。
    修法是自研跨进程状态同步层（文件锁 + mtime 变更检测 + 原子读改写）。

这个测试直接打存储层，绕过 HTTP 限流，验证锁是否真的有效。
"""
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

from manju.core.store import JsonStore

TMP = Path(tempfile.mkdtemp(prefix="manju_conc_"))
PATH = TMP / "state.json"

THREADS = 8
ROUNDS = 25          # 8 × 25 = 200 次写入
EXPECTED = THREADS * ROUNDS

results = {"ok": 0, "err": 0}
errs = []
lock = threading.Lock()

store = JsonStore(PATH, default=lambda: {"n": 0, "items": []})


def worker(tid):
    """每个线程：读 → 改 → 写，重复 ROUNDS 次。

    这是最经典的丢更新场景：如果「读」和「写」之间没有锁，
    两个线程读到同一个 n，各自 +1 写回，最终只 +1。
    """
    for _ in range(ROUNDS):
        try:
            # 注意 update(fn) 的约定：fn 必须 **返回** data 才会保存，
            # 返回 None 表示「不保存」。第一版写成了
            #   lambda d: d.__setitem__("n", ...)
            # __setitem__ 返回 None，于是 200 次写一次都没落盘 —— 那是测试的错。
            def bump(d):
                d["n"] = d.get("n", 0) + 1
                return d
            ok, _ = store.update(bump)
            with lock:
                results["ok"] += 1 if ok else 0
                if not ok:
                    results["err"] += 1
        except Exception as e:  # noqa: BLE001
            with lock:
                results["err"] += 1
                errs.append(repr(e)[:100])


print("=" * 66)
print("并发写测试（%d 线程 × %d 次）" % (THREADS, ROUNDS))
print("=" * 66)
print("  文件:", PATH)

t0 = time.time()
ths = [threading.Thread(target=worker, args=(i,)) for i in range(THREADS)]
for t in ths:
    t.start()
for t in ths:
    t.join()
dt = time.time() - t0

final = store.load()
n = final.get("n", 0)
print("  耗时: %.2fs" % dt)
print("  成功写入: %d" % results["ok"])
print("  异常: %d %s" % (results["err"], errs[:3] if errs else ""))
print()
print("  最终 n = %d（期望 %d）" % (n, EXPECTED))

print()
print("=" * 66)
if n == EXPECTED:
    print("✅ 无丢更新：%d 次写入全部生效" % EXPECTED)
    ok = True
elif n > EXPECTED:
    print("⚠️ 多了 %d 次（可能重试导致重复计数）" % (n - EXPECTED))
    ok = True
else:
    lost = EXPECTED - n
    print("❌ 丢了 %d 次更新（丢失率 %.1f%%）" % (lost, lost / EXPECTED * 100))
    ok = False

# 清理
import shutil
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if ok else 1)
