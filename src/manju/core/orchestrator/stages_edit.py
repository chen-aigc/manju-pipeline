# -*- coding: utf-8 -*-
"""成片阶段与汇报：合成、字幕、调色、导出清单、最终统计。

这是花钱最多的一段（视频合成 + 调色），失败处理最多。"""

import json
import time
from pathlib import Path
from .. import atomic, integrity, state
from ..cost import fmt_yuan
from ...plugins import registry


class StagesEditMixin:
    # ---------------- 初剪 ----------------
    def _stage_edit(self, script):
        pe = self._prog()
        if pe is not None:
            pe.start_stage(self.job_id, 'edit', total=1, label='成片')
            pe.ensure_item(self.job_id, 'edit', 'edit', label='剪辑合成')
            pe.start_item(self.job_id, 'edit', 'edit', label='剪辑合成')
            pe.log(self.job_id, '开始剪辑合成', stage='edit', item='edit')
        ep = self.p("edit")
        audio = self.chapter_dir / "audio" / "full.mp3"
        srt = self.chapter_dir / (f"chapter_{self.chapter:03d}.srt")
        bgm = self.chapter_dir / "audio" / "bgm_track.mp3"
        if not bgm.exists():
            bgm = None

        out = self.chapter_dir / (f"chapter_{self.chapter:03d}.mp4")

        # 复用：成片比所有输入都新，且校验通过 → 不重渲染
        if self.resume and out.exists():
            newer = self._is_newer_than(out, [audio, bgm, srt,
                                              self.chapter_dir / "script.json"])
            if newer:
                ok, _ = integrity.validate_video(out)
                if ok:
                    print("[编排] 复用已有成片（输入未变）")
                    self.result.video = out
                    self.state.set_item("edit", state.ItemStatus.OK,
                                        path=str(out), note="复用")
                    if pe is not None:
                        pe.skip_item(self.job_id, "edit", "edit",
                                     reason="复用已有成片")
                        pe.finish_stage(self.job_id, "edit", ok=True)
                    return {"video": out, "pack": self._existing_pack()}

        t0 = time.time()
        res = ep.build(self.chapter_dir, script.get("shots") or [],
                       audio if audio.exists() else None, bgm,
                       srt if srt.exists() else None)

        # 人工剪辑：只出了素材包，等人工剪完再回来
        if not res.video or not Path(res.video).exists():
            if res.pack_dir is not None:
                self.state.set_item("edit", state.ItemStatus.DEGRADED,
                                    pack=str(res.pack_dir),
                                    note="等待人工剪辑")
                self._record("edit", ep.name, res.cost, status="degraded",
                             msg="已导出素材包，等待人工剪辑",
                             elapsed=time.time() - t0)
                self._todo("edit", None,
                           "已导出素材包，等你剪好放到 manual/final.mp4",
                           {"pack": str(res.pack_dir)})
                self.result.pack = res.pack_dir
                self.result.video = None
                self.result.needs_manual = True
                print(f"[编排] 素材包已导出：{res.pack_dir}")
                print("[编排] 剪好后把成片放到 manual/final.mp4，再跑一次即可")
                return {"video": None, "pack": res.pack_dir}

            if pe is not None:
                pe.finish_item(self.job_id, "edit", "edit", ok=False,
                               elapsed=time.time() - t0,
                               error="剪辑没有产出")
                pe.finish_stage(self.job_id, "edit", ok=False,
                                error="剪辑没有产出")
            raise RuntimeError("剪辑没有产出成片，也没有素材包")

        self._record("edit", ep.name, res.cost, elapsed=time.time() - t0)
        self._spend("edit", shot_idx=None,
                    amount=float(getattr(res.cost, "yuan", 0) or 0))

        # 成片落到标准命名：优先硬链接（同卷零成本），失败才复制
        if Path(res.video) != out:
            try:
                how, p = atomic.link_or_copy(
                    res.video, out, verify=integrity.validate_video)
                if how == "copy":
                    try:
                        Path(res.video).unlink()   # 复制成功后删原件，避免双份
                    except OSError:
                        pass
            except Exception:  # noqa: BLE001
                # 硬链接失败回落普通复制
                atomic.atomic_copy(res.video, out)

        self.result.video = out
        self.result.pack = res.pack_dir
        self.state.set_item("edit", state.ItemStatus.OK, path=str(out))
        print(f"[编排] 成片 {out.name} {out.stat().st_size / 1024 / 1024 if out.exists() else 0:.1f}MB")

        # 完成追踪
        if pe is not None:
            pe.finish_item(self.job_id, "edit", "edit", ok=True,
                           cost=float(getattr(res.cost, "yuan", 0) or 0),
                           elapsed=time.time() - t0,
                           detail={"video": str(out),
                                   "size_mb": round(out.stat().st_size / 1024 / 1024, 2)
                                   if out.exists() else 0,
                                   "provider": ep.name})
            pe.log(self.job_id, f"成片完成 {out.name}",
                   stage="edit", item="edit")
            pe.finish_stage(self.job_id, "edit", ok=True)

        return {"video": out, "pack": res.pack_dir}

    # ---------------- 报表 ----------------
    def _stage_report(self, script):
        lg = self._log or registry.pick("log")

        # 汇总事件
        try:
            lg.log({"stage": "summary", "status": "ok",
                    "cost_si": self.ledger.known_si,
                    "detail": f"已知 {fmt_yuan(self.ledger.known_si)} 元，未知 {self.ledger.unknown_count} 次"})
        except Exception:  # noqa: BLE001
            pass

        out = self.chapter_dir / "report.xlsx"
        rep = None
        try:
            rep = lg.emit(out)
        except Exception as exc:  # noqa: BLE001
            print(f"[编排] 报表失败：{exc}")

        # 成本明细另存 json（给程序读）
        atomic.atomic_write_text(
            self.chapter_dir / "cost.json",
            json.dumps({"summary": self.ledger.summary(),
                        "records": self.ledger.records},
                       ensure_ascii=False, indent=2))

        self.result.report = rep
        return {"report": rep}
