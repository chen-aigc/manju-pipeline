# -*- coding: utf-8 -*-
"""跑一次 40 镜全量（mock 模式，不调任何付费接口）。

为什么必须跑：
    之前只验证过 21 镜（干净样本），后 19 镜走的是另一批图。
    40 镜的完整流程、熔断、断点续跑、成片合成都没在满编状态下跑过。

怎么保证不花钱：
    通过 /api/jobs 的 providers 参数逐个覆盖：
        script  mock       （假剧本，不调大模型）
        image   placeholder（本地生成的占位图，不调出图 API）
        video   null       （跳过视频，不调视频 API）
        tts     mock       （假配音，本地合成静音）
        bgm     none       （不加背景音乐）
        edit    rhythm     （纯 ffmpeg 拼接，本地）
    全程零 API 调用，成本应为 ¥0。

它会验证这些事：
    · 40 镜能不能跑完
    · 熔断有没有误触发（mock 全是成功，不该触发）
    · 每镜的状态记录对不对
    · 成片能不能合成出来
    · 中途失败能不能断点续跑（这部分单独测）
"""
import json
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8501"
PROJECT = "__full_mock_40__"


def call(path, method="GET", body=None, timeout=30):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:  # noqa: BLE001
            return e.code, {"raw": raw[:200]}
    except Exception as e:  # noqa: BLE001
        return 0, {"error": repr(e)[:150]}


print("=" * 70)
print("40 镜全量测试（mock 模式，零成本）")
print("=" * 70)

# ---- 1. 记录开始前的花费 ----
st, before = call("/api/usage")
t0 = (before.get("stats") or {}).get("total") or {}
cost0 = float(t0.get("cost_yuan") or 0)
calls0 = int(t0.get("calls") or 0)
print("  开始前：¥%.4f（%d 次调用）" % (cost0, calls0))

# ---- 2. 提交 40 镜任务 ----
payload = {
    "project": PROJECT,
    "chapter": 1,
    "target_shots": 40,
    "topic": "一个落魄少年在雪夜被女主人收留，两人从戒备到信任",
    "providers": {
        "script": "mock",
        "image": "placeholder",
        "video": "null",
        "tts": "mock",
        "bgm": "none",
        "edit": "rhythm",
    },
}
print()
print("  提交任务（40 镜，全 mock）…")
st, job = call("/api/jobs", "POST", payload)
if st != 200:
    print("  ❌ 提交失败: %s %s" % (st, job))
    sys.exit(1)
jid = job.get("id")
print("  ✅ 任务 %s 已创建，target_shots=%s" % (jid, job.get("target_shots")))

# ---- 3. 轮询进度 ----
print()
print("  等待执行（最多 6 分钟）…")
last_stage = ""
last_pct = -1
t_start = time.time()
final = None
for i in range(180):          # 180 × 2s = 6 分钟
    time.sleep(2)
    st, d = call("/api/jobs/%s" % jid)
    if st != 200:
        continue
    status = d.get("status")
    stage = d.get("stage") or ""
    prog = d.get("progress") or {}
    done = prog.get("done", 0)
    total = prog.get("total", 0)
    pct = int(done / total * 100) if total else 0

    if stage != last_stage or pct != last_pct:
        print("    [%3ds] %-8s %-8s %d/%d (%d%%)"
              % (time.time() - t_start, status, stage, done, total, pct))
        last_stage = stage
        last_pct = pct

    if status in ("done", "failed", "cancelled", "pending"):
        final = d
        break

if final is None:
    print("  ⚠️ 超时未结束")
    st, final = call("/api/jobs/%s" % jid)

# ---- 4. 结果 ----
print()
print("=" * 70)
print("结果")
print("=" * 70)
print("  状态:", final.get("status"))
print("  耗时: %.1f 秒" % (time.time() - t_start))
if final.get("error"):
    print("  错误:", str(final.get("error"))[:300])

res = final.get("result") or {}
print("  成片: %s" % (res.get("cost_total") and "有" or "—"))
for r in (res.get("results") or []):
    print("    第%s集 ok=%s 视频=%s"
          % (r.get("chapter"), r.get("ok"), bool(r.get("video"))))
    print("      计数:", json.dumps(r.get("counts") or {}, ensure_ascii=False))
    if r.get("errors"):
        print("      错误:", r.get("errors")[:2])

# ---- 5. 成本核对 ----
st, after = call("/api/usage")
t1 = (after.get("stats") or {}).get("total") or {}
cost1 = float(t1.get("cost_yuan") or 0)
calls1 = int(t1.get("calls") or 0)
print()
print("  结束花费：¥%.4f（%d 次调用）" % (cost1, calls1))
print("  本次花费：¥%.4f" % (cost1 - cost0))
if abs(cost1 - cost0) < 0.001:
    print("  ✅ 零成本（mock 模式没有调付费接口）")
else:
    print("  ⚠️ 产生了花费，需要检查是不是有接口没走 mock")

# ---- 6. 数据落盘检查 ----
print()
print("=" * 70)
print("数据落盘")
print("=" * 70)
st, detail = call("/api/projects/%s/1" % PROJECT)
if st == 200:
    print("  镜头数:", detail.get("shot_count"))
    print("  成片:", "有" if detail.get("video_url") else "无")
    ss = detail.get("shot_stats") or {}
    print("  镜头状态:", json.dumps(ss, ensure_ascii=False))
    shots = detail.get("shots") or []
    ok_n = sum(1 for s in shots if (s.get("status") or "") in ("ok", "done"))
    print("  正常镜头: %d / %d" % (ok_n, len(shots)))
else:
    print("  ❌ 取不到详情:", st, detail)
