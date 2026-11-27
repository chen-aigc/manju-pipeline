# -*- coding: utf-8 -*-
"""给 video / audio / edit 阶段加进度追踪"""

import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\core\orchestrator.py'
t = io.open(P, encoding='utf-8').read()
orig = t
changes = []

# ============ 1. video 阶段 ============
old_v = '''            vp.config.update({"out_path": out, "shot_index": idx})
            dur = float(shot.get("_duration") or 3.0)
            t0 = time.time()
            try:
                vr = vp.generate(img, shot.get("image_prompt_en") or "",
                                 duration=min(5.0, max(2.0, dur)))'''
new_v = '''            vp.config.update({"out_path": out, "shot_index": idx})
            dur = float(shot.get("_duration") or 3.0)
            v_item = "shot_%03d" % idx
            pv = self._prog()
            if pv is not None:
                pv.start_item(self.job_id, "video", v_item,
                              label="第%d镜视频" % idx)
                pv.log(self.job_id, "视频 第%d镜 开始" % idx,
                       stage="video", item=v_item)
            t0 = time.time()
            try:
                vr = vp.generate(img, shot.get("image_prompt_en") or "",
                                 duration=min(5.0, max(2.0, dur)))'''
if old_v in t:
    t = t.replace(old_v, new_v, 1)
    changes.append("video 阶段开头")

# video 成功
old_vok = '''                    self.state.set_item(key, state.ItemStatus.OK, path=str(out))
                    self._record("video", vp.name, vr.cost, shot=idx,
                                 elapsed=time.time() - t0)'''
new_vok = '''                    self.state.set_item(key, state.ItemStatus.OK, path=str(out))
                    self._record("video", vp.name, vr.cost, shot=idx,
                                 elapsed=time.time() - t0)
                    if pv is not None:
                        pv.finish_item(
                            self.job_id, "video", v_item, ok=True,
                            cost=float(getattr(vr.cost, "si", 0) or 0) / 10000.0,
                            elapsed=time.time() - t0,
                            detail={"provider": vp.name,
                                    "duration": getattr(vr, "duration", 0),
                                    "path": str(out)})
                        pv.log(self.job_id, "视频 第%d镜 完成" % idx,
                               stage="video", item=v_item)'''
if old_vok in t:
    t = t.replace(old_vok, new_vok, 1)
    changes.append("video 成功分支")

# video 降级
old_vdeg = '''                    self._record("video", vp.name, vr.cost, shot=idx,
                                 status="degraded", msg="降级为静态图",
                                 elapsed=time.time() - t0)'''
new_vdeg = '''                    self._record("video", vp.name, vr.cost, shot=idx,
                                 status="degraded", msg="降级为静态图",
                                 elapsed=time.time() - t0)
                    if pv is not None:
                        pv.finish_item(self.job_id, "video", v_item, ok=True,
                                       elapsed=time.time() - t0,
                                       detail={"degraded": True,
                                               "reason": "用静态图"})
                        pv.log(self.job_id, "视频 第%d镜 降级为静态图" % idx,
                               stage="video", item=v_item)'''
if old_vdeg in t:
    t = t.replace(old_vdeg, new_vdeg, 1)
    changes.append("video 降级分支")

# video 失败
old_vfail = '''                self._todo("video", idx, str(exc)[:200],
                           {"image": str(img), "prompt": shot.get("image_prompt_en")})'''
new_vfail = '''                self._todo("video", idx, str(exc)[:200],
                           {"image": str(img), "prompt": shot.get("image_prompt_en")})
                if pv is not None:
                    pv.finish_item(self.job_id, "video", v_item, ok=False,
                                   elapsed=time.time() - t0,
                                   error=str(exc)[:200])
                    pv.log(self.job_id, "视频 第%d镜 失败：%s"
                           % (idx, str(exc)[:60]),
                           stage="video", item=v_item)'''
if old_vfail in t:
    t = t.replace(old_vfail, new_vfail, 1)
    changes.append("video 失败分支")

# ============ 2. audio 阶段 ============
old_a = '''        audio_dir = self.chapter_dir / "audio"
        all_files, cursor = [], 0.0
        any_new = False'''
new_a = '''        audio_dir = self.chapter_dir / "audio"
        all_files, cursor = [], 0.0
        any_new = False

        pa = self._prog()
        if pa is not None:
            n_lines = 0
            for _s in (script.get("shots") or []):
                try:
                    n_lines += len(shots_mod.shot_lines(_s))
                except Exception:  # noqa: BLE001
                    pass
            pa.start_stage(self.job_id, "audio", total=n_lines, label="配音")'''
if old_a in t:
    t = t.replace(old_a, new_a, 1)
    changes.append("audio 阶段开头")

# ============ 3. video 阶段开头（在 for 循环前）============
old_vstart = '''        for shot in script.get("shots") or []:
            idx = int(shot["index"])
            img = images / ("shot_%02d.png" % idx)'''
new_vstart = '''        pv0 = self._prog()
        if pv0 is not None:
            pv0.start_stage(self.job_id, "video",
                            total=len(script.get("shots") or []), label="视频")

        for shot in script.get("shots") or []:
            idx = int(shot["index"])
            img = images / ("shot_%02d.png" % idx)'''
if old_vstart in t:
    t = t.replace(old_vstart, new_vstart, 1)
    changes.append("video 阶段 start_stage")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改完成：")
for c in changes:
    print("  -", c)
print()
print("文件长度:", len(orig), "->", len(t))
if len(changes) < 4:
    print("警告：部分替换未命中，请检查")
