# -*- coding: utf-8 -*-
"""把熔断器接进出图 / 视频阶段，并让熔断能穿透中止整个任务。

改动四处：
    1. orchestrator._stage_image  —— 出图循环加熔断
    2. orchestrator._stage_video  —— 视频循环加熔断（更贵，¥4/条）
    3. orchestrator.run           —— CircuitOpen 不吞掉，往上抛
    4. jobs._execute              —— 收到 CircuitOpen 就中止整个任务，不跑下一集
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ORC = Path(r"D:\deepseek文件区\manju\src\manju\core\orchestrator.py")
JOBS = Path(r"D:\deepseek文件区\manju\src\manju\web\jobs.py")

n_ok = 0


def rep(path, old, new, label):
    global n_ok
    t = path.read_text(encoding="utf-8")
    if old not in t:
        print("  ❌ %s —— 没匹配到" % label)
        return
    if new in t:
        print("  ⏭ %s —— 已存在" % label)
        return
    t = t.replace(old, new, 1)
    path.write_text(t, encoding="utf-8")
    n_ok += 1
    print("  ✅ %s" % label)


# ---------------- 1. 出图阶段 ----------------
rep(ORC,
    '        for shot in all_shots:\n'
    '            idx = int(shot["index"])\n'
    '            out = images / (f"shot_{idx:02d}.png")',
    '        # 熔断器：连续失败或花费超限就中止，别把钱继续扔进去\n'
    '        from .circuit import CircuitBreaker, CircuitOpen\n'
    '        cb = CircuitBreaker("出图")\n'
    '\n'
    '        for shot in all_shots:\n'
    '            idx = int(shot["index"])\n'
    '            out = images / (f"shot_{idx:02d}.png")',
    "出图循环加熔断器")

rep(ORC,
    '                self._spend("image", shot_idx=idx,\n'
    '                            amount=float(getattr(res.cost, "yuan", 0) or 0))',
    '                self._spend("image", shot_idx=idx,\n'
    '                            amount=float(getattr(res.cost, "yuan", 0) or 0))\n'
    '                # 成功：清零连续失败计数，并累加本阶段花费\n'
    '                cb.success()\n'
    '                cb.add_cost(float(getattr(res.cost, "yuan", 0) or 0))',
    "出图成功分支")

rep(ORC,
    '                self._todo("image", idx, str(exc)[:200],\n'
    '                           {"prompt": pos, "out": str(out)})',
    '                self._todo("image", idx, str(exc)[:200],\n'
    '                           {"prompt": pos, "out": str(out)})\n'
    '                # 失败：连续失败达到阈值会抛 CircuitOpen，中止整个阶段\n'
    '                cb.fail(str(exc))',
    "出图失败分支")

# ---------------- 2. 视频阶段 ----------------
rep(ORC,
    '        for shot in script.get("shots") or []:\n'
    '            idx = int(shot["index"])',
    '        # 熔断器：视频比出图贵得多（¥4/条），连续失败必须立刻停\n'
    '        from .circuit import CircuitBreaker as _CB2\n'
    '        cbv = _CB2("视频")\n'
    '\n'
    '        for shot in script.get("shots") or []:\n'
    '            idx = int(shot["index"])',
    "视频循环加熔断器")

rep(ORC,
    '                    self._spend("video", shot_idx=idx,\n'
    '                                amount=float(getattr(vr.cost, "yuan", 0) or 0))',
    '                    self._spend("video", shot_idx=idx,\n'
    '                                amount=float(getattr(vr.cost, "yuan", 0) or 0))\n'
    '                    cbv.success()\n'
    '                    cbv.add_cost(float(getattr(vr.cost, "yuan", 0) or 0))',
    "视频成功分支")

rep(ORC,
    '                self._todo("video", idx, str(exc)[:200],\n'
    '                           {"image": str(img), "prompt": shot.get("image_prompt_en")})',
    '                self._todo("video", idx, str(exc)[:200],\n'
    '                           {"image": str(img), "prompt": shot.get("image_prompt_en")})\n'
    '                cbv.fail(str(exc))',
    "视频失败分支")

# ---------------- 3. run() 不吞熔断 ----------------
rep(ORC,
    '                try:\n'
    '                    out = fn(script) if st == "script" else fn(script)\n'
    '                    if st == "script":\n'
    '                        script = out\n'
    '                except Exception as exc:  # noqa: BLE001',
    '                try:\n'
    '                    out = fn(script) if st == "script" else fn(script)\n'
    '                    if st == "script":\n'
    '                        script = out\n'
    '                except CircuitOpen as exc:\n'
    '                    # 熔断：不吞掉。吞掉会继续跑后面的阶段，等于白烧钱。\n'
    '                    self.result.errors.append(str(exc))\n'
    '                    self.state.data["stage"] = "circuit_open"\n'
    '                    self.state.data["circuit_open"] = exc.reason\n'
    '                    self.state.save()\n'
    '                    print(f"[编排] ⚠️ {exc}")\n'
    '                    raise\n'
    '                except Exception as exc:  # noqa: BLE001',
    "run() 熔断穿透")

# run() 顶部需要能 import 到 CircuitOpen
rep(ORC,
    '    def run(self, stages=None):\n'
    '        stages = stages or STAGES\n'
    '        t_all = time.time()',
    '    def run(self, stages=None):\n'
    '        from .circuit import CircuitOpen\n'
    '\n'
    '        stages = stages or STAGES\n'
    '        t_all = time.time()',
    "run() 导入 CircuitOpen")

# ---------------- 4. jobs 收到熔断就中止整个任务 ----------------
rep(JOBS,
    '                try:\n'
    '                    res = orc.run(stages=job.stages)\n'
    '                except Exception as exc:  # noqa: BLE001\n'
    '                    job.error = f"第{ch}集：{exc}"',
    '                try:\n'
    '                    res = orc.run(stages=job.stages)\n'
    '                except Exception as exc:  # noqa: BLE001\n'
    '                    # 熔断触发：说明账号欠费/服务挂了，继续跑下一集只会继续失败。\n'
    '                    # 直接中止整个任务，并把原因写清楚给人看。\n'
    '                    from ..core.circuit import CircuitOpen as _CO\n'
    '                    if isinstance(exc, _CO):\n'
    '                        job.error = str(exc)[:500]\n'
    '                        job.status = "failed"\n'
    '                        all_ok = False\n'
    '                        print(f"[jobs] ⚠️ {exc}，中止整个任务")\n'
    '                        break\n'
    '                    job.error = f"第{ch}集：{exc}"',
    "jobs 中止整个任务")

print()
print("=" * 60)
print("改动 %d 处" % n_ok)
