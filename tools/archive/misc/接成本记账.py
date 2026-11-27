# -*- coding: utf-8 -*-
"""把成本记账接到各阶段的成功分支。"""

import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\core\orchestrator.py'
t = io.open(P, encoding='utf-8').read()
changes = []

# 1. image 成功
old = '''                self._record("image", ip.name, res.cost, shot=idx,
                             elapsed=time.time() - t0)

                # 一致性检查 + 剧情状态记录'''
new = '''                self._record("image", ip.name, res.cost, shot=idx,
                             elapsed=time.time() - t0)
                self._spend("image", shot_idx=idx,
                            amount=float(getattr(res.cost, "si", 0) or 0) / 10000.0)

                # 一致性检查 + 剧情状态记录'''
if old in t:
    t = t.replace(old, new, 1)
    changes.append("image 成功记账")

# 2. image 失败（成本未知，按估价记）
old2 = '''                self._todo("image", idx, str(exc)[:200],
                           {"prompt": pos, "out": str(out)})'''
new2 = '''                self._todo("image", idx, str(exc)[:200],
                           {"prompt": pos, "out": str(out)})
                # 失败也可能已经花钱（比如 API 返回错误但计费）
                self._spend("image", shot_idx=idx, amount=0.0)'''
if old2 in t:
    t = t.replace(old2, new2, 1)
    changes.append("image 失败分支")

# 3. video 成功
old3 = '''                    self._record("video", vp.name, vr.cost, shot=idx,
                                 elapsed=time.time() - t0)
                    if pv is not None:'''
new3 = '''                    self._record("video", vp.name, vr.cost, shot=idx,
                                 elapsed=time.time() - t0)
                    self._spend("video", shot_idx=idx,
                                amount=float(getattr(vr.cost, "si", 0) or 0) / 10000.0)
                    if pv is not None:'''
if old3 in t:
    t = t.replace(old3, new3, 1)
    changes.append("video 成功记账")

# 4. audio 成功
old4 = '''                    self._record("audio", tp.name, res.cost, shot=idx,
                                 elapsed=time.time() - t0)
                    if pa is not None:'''
new4 = '''                    self._record("audio", tp.name, res.cost, shot=idx,
                                 elapsed=time.time() - t0)
                    self._spend("audio", shot_idx=idx,
                                amount=float(getattr(res.cost, "si", 0) or 0) / 10000.0)
                    if pa is not None:'''
if old4 in t:
    t = t.replace(old4, new4, 1)
    changes.append("audio 成功记账")

# 5. script 成功（无 shot）
old5 = '''        self._record("script", sp.name, res.cost, elapsed=time.time() - t0)
        self.state.set_item("script", state.ItemStatus.OK, path=str(existing))'''
new5 = '''        self._record("script", sp.name, res.cost, elapsed=time.time() - t0)
        self._spend("script", shot_idx=None,
                    amount=float(getattr(res.cost, "si", 0) or 0) / 10000.0)
        self.state.set_item("script", state.ItemStatus.OK, path=str(existing))'''
if old5 in t:
    t = t.replace(old5, new5, 1)
    changes.append("script 记账")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
