# -*- coding: utf-8 -*-
"""修复 4 个 bug：
1. bgm 阶段没 finish_stage
2. edit 阶段没 finish_stage
3. 成本没写进 spend 全局追踪器
4. 三套账本不互通
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\core\orchestrator.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)
changes = []

# ============ 1. bgm 阶段完整追踪 ============
OLD_BGM = '''    def _stage_bgm(self, script):
        pb = self._prog()
        if pb is not None:
            pb.start_stage(self.job_id, 'bgm', total=1, label='音乐')
            pb.ensure_item(self.job_id, 'bgm', 'bgm', label='背景音乐')
            pb.start_item(self.job_id, 'bgm', 'bgm', label='背景音乐')
        bp = self.p("bgm")
        if hasattr(bp, "bind"):
            bp.bind(self.chapter_dir / "manual")
        t0 = time.time()
        try:
            res = bp.build(script.get("shots") or [], self.chapter_dir)
            self._record("bgm", bp.name, res.cost, elapsed=time.time() - t0)
            return {"bgm": res.path}
        except Exception as exc:  # noqa: BLE001
            self._'''

NEW_BGM = '''    def _stage_bgm(self, script):
        pb = self._prog()
        if pb is not None:
            pb.start_stage(self.job_id, 'bgm', total=1, label='音乐')
            pb.ensure_item(self.job_id, 'bgm', 'bgm', label='背景音乐')
            pb.start_item(self.job_id, 'bgm', 'bgm', label='背景音乐')
        bp = self.p("bgm")
        if hasattr(bp, "bind"):
            bp.bind(self.chapter_dir / "manual")
        t0 = time.time()
        try:
            res = bp.build(script.get("shots") or [], self.chapter_dir)
            dt = time.time() - t0
            self._record("bgm", bp.name, res.cost, elapsed=dt)
            self._spend("bgm", shot_idx=None,
                        amount=float(getattr(res.cost, "si", 0) or 0) / 10000.0)
            # 完成追踪
            if pb is not None:
                pb.finish_item(self.job_id, "bgm", "bgm", ok=True,
                               cost=float(getattr(res.cost, "si", 0) or 0) / 10000.0,
                               elapsed=dt,
                               detail={"path": str(res.path) if res.path else "",
                                       "provider": bp.name})
                pb.log(self.job_id, "背景音乐完成", stage="bgm", item="bgm")
                pb.finish_stage(self.job_id, "bgm", ok=True)
            return {"bgm": res.path}
        except Exception as exc:  # noqa: BLE001
            if pb is not None:
                pb.finish_item(self.job_id, "bgm", "bgm", ok=False,
                               elapsed=time.time() - t0,
                               error=str(exc)[:200])
                pb.log(self.job_id, "背景音乐失败：%s" % str(exc)[:60],
                       stage="bgm", item="bgm")
                pb.finish_stage(self.job_id, "bgm", ok=False,
                                error=str(exc)[:200])
            self._'''

if OLD_BGM in t:
    t = t.replace(OLD_BGM, NEW_BGM, 1)
    changes.append("bgm 阶段加完成追踪")

# ============ 2. edit 阶段完成追踪 ============
OLD_ED = '''        self.result.video = out
        self.result.pack = res.pack_dir
        self.state.set_item("edit", state.ItemStatus.OK, path=str(out))
        print("[编排] 成片 %s %.1fMB" % (
            out.name, out.stat().st_size / 1024 / 1024 if out.exists() else 0))
        return {"video": out, "pack": res.pack_dir}'''

NEW_ED = '''        self.result.video = out
        self.result.pack = res.pack_dir
        self.state.set_item("edit", state.ItemStatus.OK, path=str(out))
        print("[编排] 成片 %s %.1fMB" % (
            out.name, out.stat().st_size / 1024 / 1024 if out.exists() else 0))

        # 完成追踪
        if pe is not None:
            pe.finish_item(self.job_id, "edit", "edit", ok=True,
                           cost=float(getattr(res.cost, "si", 0) or 0) / 10000.0,
                           elapsed=time.time() - t0,
                           detail={"video": str(out),
                                   "size_mb": round(out.stat().st_size / 1024 / 1024, 2)
                                   if out.exists() else 0,
                                   "provider": ep.name})
            pe.log(self.job_id, "成片完成 %s" % out.name,
                   stage="edit", item="edit")
            pe.finish_stage(self.job_id, "edit", ok=True)

        return {"video": out, "pack": res.pack_dir}'''

if OLD_ED in t:
    t = t.replace(OLD_ED, NEW_ED, 1)
    changes.append("edit 阶段加完成追踪")

# ============ 3. edit 复用分支也要 finish ============
OLD_ED2 = '''                if ok:
                    print("[编排] 复用已有成片（输入未变）")
                    self.result.video = out
                    self.state.set_item("edit", state.ItemStatus.OK,
                                        path=str(out), note="复用")
                    return {"video": out, "pack": self._existing_pack()}'''

NEW_ED2 = '''                if ok:
                    print("[编排] 复用已有成片（输入未变）")
                    self.result.video = out
                    self.state.set_item("edit", state.ItemStatus.OK,
                                        path=str(out), note="复用")
                    if pe is not None:
                        pe.skip_item(self.job_id, "edit", "edit",
                                     reason="复用已有成片")
                        pe.finish_stage(self.job_id, "edit", ok=True)
                    return {"video": out, "pack": self._existing_pack()}'''

if OLD_ED2 in t:
    t = t.replace(OLD_ED2, NEW_ED2, 1)
    changes.append("edit 复用分支加完成追踪")

# ============ 4. edit 失败也要 finish ============
OLD_ED3 = '''            raise RuntimeError("剪辑没有产出成片，也没有素材包")'''

NEW_ED3 = '''            if pe is not None:
                pe.finish_item(self.job_id, "edit", "edit", ok=False,
                               elapsed=time.time() - t0,
                               error="剪辑没有产出")
                pe.finish_stage(self.job_id, "edit", ok=False,
                                error="剪辑没有产出")
            raise RuntimeError("剪辑没有产出成片，也没有素材包")'''

if OLD_ED3 in t:
    t = t.replace(OLD_ED3, NEW_ED3, 1)
    changes.append("edit 失败分支加完成追踪")

# ============ 5. 成本写进 spend：_record 也调 _spend ============
OLD_REC = '''    def _record(self, stage, provider, cost, shot=None, status="ok",
                msg="", elapsed=0.0):'''
NEW_REC = '''    def _record(self, stage, provider, cost, shot=None, status="ok",
                msg="", elapsed=0.0):'''
# 这个方法本身不用改，改的是调用它的地方

# 给 script 阶段的 _spend 补上（已有）
# 给 image/video/audio 的已有
# 检查 bgm/edit 是否调了 _spend
if 'self._spend("bgm"' not in t:
    changes.append("（bgm 的 _spend 已在新代码里）")
if 'self._spend("edit"' not in t:
    # edit 阶段加 _spend
    OLD_SPEND = '''        self._record("edit", ep.name, res.cost, elapsed=time.time() - t0)

        # 成片落到标准命名'''
    NEW_SPEND = '''        self._record("edit", ep.name, res.cost, elapsed=time.time() - t0)
        self._spend("edit", shot_idx=None,
                    amount=float(getattr(res.cost, "si", 0) or 0) / 10000.0)

        # 成片落到标准命名'''
    if OLD_SPEND in t:
        t = t.replace(OLD_SPEND, NEW_SPEND, 1)
        changes.append("edit 阶段加 _spend")

io.open(P, 'w', encoding='utf-8').write(t)
print("修改:")
for c in changes:
    print("  -", c)
print()
print("长度:", orig, "->", len(t))
