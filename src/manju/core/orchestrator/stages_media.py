# -*- coding: utf-8 -*-
"""视频 / 配音 / BGM 三个阶段。

三者共同点：都调外部生成服务 + 都要落盘校验，失败模式相似
（超时、内容不合规、额度不足），所以放在一起。"""

import json
import time
from pathlib import Path
from .. import atomic, integrity, state
from .. import video_prompt
from ..cost import Cost
from ... import config, shots as shots_mod
from ... import tts as tts_mod
from ...plugins import base as pbase
from .base import _normalize, _video_prompt_for


class StagesMediaMixin:
    # ---------------- 视频 ----------------
    def _stage_video(self, script):
        if not script:
            raise RuntimeError("没有剧本")
        vp = self.p("video")
        if hasattr(vp, "bind"):
            vp.bind(self.chapter_dir / "manual" / "videos_ok",
                    self.chapter_dir / "manual_todo" / "videos.json")

        videos = self.chapter_dir / "videos"
        videos.mkdir(parents=True, exist_ok=True)
        degraded = 0

        pv0 = self._prog()
        if pv0 is not None:
            n_v = sum(1 for s in (script.get("shots") or [])
                      if (self.chapter_dir / "images"
                          / (f'shot_{int(s["index"]):02d}.png')).exists())
            pv0.start_stage(self.job_id, "video", total=n_v, label="视频")
            pv0.log(self.job_id, f"阶段 video 开始（共 {n_v} 项）")

        # 熔断器：视频比出图贵得多（¥4/条），连续失败必须立刻停
        from ..circuit import CircuitBreaker as _CB2
        cbv = _CB2("视频")

        for shot in script.get("shots") or []:
            idx = int(shot["index"])
            img = self.chapter_dir / "images" / (f"shot_{idx:02d}.png")
            if not img.exists():
                continue

            key = f"video_{idx:02d}"
            out = videos / (f"shot_{idx:02d}.mp4")

            if self.state.status_of(key) in state.ItemStatus.DONE and out.exists():
                ok, _ = integrity.validate_video(out)
                if ok:
                    if pv0 is not None:
                        pv0.skip_item(self.job_id, "video",
                                      f"shot_{idx:03d}", reason="已完成")
                    continue

            manual = self._find_manual("videos_ok", idx, (".mp4", ".mov"))
            if manual is not None:
                atomic.atomic_copy(manual, out)
                self.state.set_item(key, state.ItemStatus.OK, path=str(out),
                                    note="人工视频")
                if pv0 is not None:
                    pv0.skip_item(self.job_id, "video",
                                  f"shot_{idx:03d}", reason="人工视频")
                continue

            vp.config.update({"out_path": out, "shot_index": idx})
            dur, dur_why = video_prompt.clamp_duration(shot.get("_duration"))
            v_item = f"shot_{idx:03d}"
            pv = self._prog()
            if pv is not None:
                pv.start_item(self.job_id, "video", v_item,
                              label=f"第{idx}镜视频")
                pv.log(self.job_id, f"视频 第{idx}镜 开始",
                       stage="video", item=v_item)
            t0 = time.time()
            try:
                # 视频提示词：只驱动运动，不重复首帧图里已有的长相/构图。
                # 改之前这里传的是 shot["image_prompt_en"]（一句静态画面描述），
                # 把 action_en / env_motion / camera / emotion_en 全扔了，
                # 结果成片是「静帧 + 轻微晃动」。详见 core/video_prompt.py 的注释。
                v_prompt = _video_prompt_for(shot)
                # 把实际用的提示词记进任务事件 —— 出问题时能直接看到
                # 「这一镜到底给模型喂了什么」，不用再翻日志猜。
                if pv is not None:
                    pv.log(self.job_id, f"提示词：{v_prompt[:160]}",
                           stage="video", item=v_item)
                    # 说明：这里记的是「申请时长」。实际秒数还要过插件那道
                    # 模型约束（Seedance 最短 4 秒），所以可能出现
                    # 「申请 3.45 秒、实际 4 秒」。成本按插件的实际秒数算。
                    pv.log(self.job_id, f"申请时长：{dur:g} 秒（{dur_why}）",
                           stage="video", item=v_item)
                vr = vp.generate(img, v_prompt,
                                 duration=dur)
                if vr.path and Path(vr.path).exists():
                    ok, why = integrity.validate_video(out)
                    if not ok:
                        raise pbase.ProviderError(f"视频校验失败：{why}",
                                                  provider=vp.name)

                    # 一致性校验：视频有没有崩（默认开，AUTO_CHECK_VIDEO=0 关）
                    vchk = None
                    try:
                        if getattr(config, "AUTO_CHECK_VIDEO", True):
                            from ..video_check import check_video
                            vchk = check_video(out, img)
                            if not vchk.get("ok"):
                                print(f'[视频校验] 镜 {idx:02d} 可疑：{vchk.get("reason", "")}')
                                self._todo("video", idx,
                                           f'视频可能崩坏：{vchk.get("reason", "")}',
                                           {"video": str(out),
                                            "check": vchk})
                            elif vchk.get("warn"):
                                print(f'[视频校验] 镜 {idx:02d} 轻微漂移：{vchk.get("reason", "")}')
                    except Exception as exc:  # noqa: BLE001
                        print(f"[视频校验] 镜 {idx:02d} 检查失败（继续）：{exc}")
                        vchk = None

                    self.state.set_item(key, state.ItemStatus.OK, path=str(out))
                    self._record("video", vp.name, vr.cost, shot=idx,
                                 elapsed=time.time() - t0,
                                 seconds=float(getattr(vr, "duration", 0) or dur),
                                 model=getattr(vp, "model_name", "") or "",
                                 usage=getattr(vr, "usage", None))
                    self._spend("video", shot_idx=idx,
                                amount=float(getattr(vr.cost, "yuan", 0) or 0))
                    cbv.success()
                    cbv.add_cost(float(getattr(vr.cost, "yuan", 0) or 0))
                    if pv is not None:
                        pv.finish_item(
                            self.job_id, "video", v_item, ok=True,
                            cost=float(getattr(vr.cost, "yuan", 0) or 0),
                            elapsed=time.time() - t0,
                            detail={"provider": vp.name,
                                    "duration": getattr(vr, "duration", 0),
                                    "path": str(out)})
                        pv.log(self.job_id, f"视频 第{idx}镜 完成",
                               stage="video", item=v_item)
                else:
                    # 降级：不生成视频，由初剪用静态图
                    degraded += 1
                    self.state.set_item(key, state.ItemStatus.DEGRADED,
                                        note="无视频，用静态图")
                    self._record("video", vp.name, vr.cost, shot=idx,
                                 status="degraded", msg="降级为静态图",
                                 elapsed=time.time() - t0)
                    if pv is not None:
                        pv.finish_item(self.job_id, "video", v_item, ok=True,
                                       elapsed=time.time() - t0,
                                       detail={"degraded": True,
                                               "reason": "用静态图"})
                        pv.log(self.job_id, f"视频 第{idx}镜 降级为静态图",
                               stage="video", item=v_item)
                    self._todo("video", idx, "视频未生成，已降级为静态图",
                               {"image": str(img)})
            except Exception as exc:  # noqa: BLE001
                self.state.set_item(key, state.ItemStatus.DEGRADED,
                                    error=str(exc)[:200])
                self._record("video", vp.name, Cost.unknown(0, 1200), shot=idx,
                             status="failed", msg=str(exc)[:120],
                             elapsed=time.time() - t0)
                self._todo("video", idx, str(exc)[:200],
                           {"image": str(img), "prompt": shot.get("image_prompt_en")})
                cbv.fail(str(exc))
                if pv is not None:
                    pv.finish_item(self.job_id, "video", v_item, ok=False,
                                   elapsed=time.time() - t0,
                                   error=str(exc)[:200])
                    pv.log(self.job_id, f"视频 第{idx}镜 失败：{str(exc)[:60]}",
                           stage="video", item=v_item)

        if pv0 is not None:
            pv0.finish_stage(self.job_id, "video", ok=True)
        if degraded:
            print(f"[编排] 视频降级 {degraded} 个（用静态图）")

    # ---------------- 配音 ----------------
    def _stage_audio(self, script):
        if not script:
            raise RuntimeError("没有剧本")
        tp = self.p("tts")
        if hasattr(tp, "bind"):
            tp.bind(self.chapter_dir / "manual" / "audio")

        audio_dir = self.chapter_dir / "audio"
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
            pa.start_stage(self.job_id, "audio", total=n_lines, label="配音")

        for shot in script.get("shots") or []:
            idx = int(shot["index"])
            lines = shots_mod.shot_lines(shot)
            if not lines:
                continue

            line_files, line_durs = [], []
            for k, (role, text, emo) in enumerate(lines, 1):
                out = audio_dir / (f"s{idx:02d}_{k:02d}.mp3")
                key = f"audio_{idx:02d}_{k:02d}"
                a_item = f"s{idx:02d}_{k:02d}"

                if out.exists():
                    # check_silence=True：静音文件不算「已完成」，
                    # 否则一次误覆盖（比如空跑）之后永远不会重新生成
                    ok, _ = integrity.validate_audio(out, check_silence=True)
                    if ok:
                        line_files.append(out)
                        line_durs.append(tts_mod.probe_duration(out))
                        if not self.state.is_done(key):
                            self.state.set_item(key, state.ItemStatus.OK,
                                                path=str(out), note="复用")
                        if pa is not None:
                            pa.skip_item(self.job_id, "audio", a_item,
                                         reason="复用")
                        continue

                # 人工音频优先：manual/audio/s01_01.mp3 或 s01_01_台词.mp3
                manual_audio = self._find_manual_audio(idx, k)
                if manual_audio is not None:
                    atomic.atomic_copy(manual_audio, out)
                    ok, why = integrity.validate_audio(out)
                    if ok:
                        print(f"[人工] 镜 {idx:02d} 第 {k} 句用人工配音：{manual_audio.name}")
                        line_files.append(out)
                        line_durs.append(tts_mod.probe_duration(out))
                        self.state.set_item(key, state.ItemStatus.OK,
                                            path=str(out), note="人工音频")
                        self._record("audio", "manual", Cost.zero(),
                                     shot=idx, elapsed=0,
                                     chars=len(text or ""))
                        if pa is not None:
                            pa.skip_item(self.job_id, "audio", a_item,
                                         reason="人工音频")
                        continue
                    else:
                        print(f"[人工] 镜 {idx:02d} 第 {k} 句人工配音无效（{why}），改为自动生成")
                        self._todo("audio", idx,
                                   f"人工配音无效：{why}",
                                   {"manual": str(manual_audio)})
                        try:
                            out.unlink()
                        except Exception:  # noqa: BLE001
                            pass

                if pa is not None:
                    pa.start_item(self.job_id, "audio", a_item,
                                  label=f"第{idx}镜 第{k}句")
                    pa.log(self.job_id, f"配音 第{idx}镜 第{k}句 开始",
                           stage="audio", item=a_item)

                if role and role != "旁白":
                    voice = tts_mod.voice_for(role, self.memory,
                                              fallback_role="旁白")
                else:
                    voice = tts_mod.voice_for("旁白", self.memory,
                                              fallback_role="旁白")
                rate, pitch = tts_mod.emotion_params(emo)

                tp.config.update({"out_path": out})
                t0 = time.time()
                try:
                    res = tp.synthesize(text, voice, rate=rate, pitch=pitch)
                    # 一律以文件实测时长为准：插件报的可能是估算值，
                    # 两次运行用不同来源会让 script.json 反复变化
                    d = tts_mod.probe_duration(out) or res.duration
                    line_files.append(out)
                    line_durs.append(d)
                    any_new = True
                    self.state.set_item(key, state.ItemStatus.OK, path=str(out))
                    self._record("audio", tp.name, res.cost, shot=idx,
                                 elapsed=time.time() - t0)
                    self._spend("audio", shot_idx=idx,
                                amount=float(getattr(res.cost, "yuan", 0) or 0))
                    if pa is not None:
                        pa.finish_item(
                            self.job_id, "audio", a_item, ok=True,
                            cost=float(getattr(res.cost, "yuan", 0) or 0),
                            elapsed=time.time() - t0,
                            detail={"voice": voice, "duration": round(d, 2),
                                    "text": text[:40]})
                        pa.log(self.job_id,
                               f"配音 第{idx}镜 第{k}句 完成 {d:.1f}s",
                               stage="audio", item=a_item)
                except Exception as exc:  # noqa: BLE001
                    self.state.set_item(key, state.ItemStatus.FAILED,
                                        error=str(exc)[:200])
                    self._todo("audio", idx, str(exc)[:200],
                               {"text": text, "out": str(out)})
                    self._record("audio", tp.name, Cost.unknown(0, 0), shot=idx,
                                 status="failed", msg=str(exc)[:120],
                                 elapsed=time.time() - t0)
                    if pa is not None:
                        pa.finish_item(self.job_id, "audio", a_item, ok=False,
                                       elapsed=time.time() - t0,
                                       error=str(exc)[:200])
                        pa.log(self.job_id, f"配音 第{idx}镜 第{k}句 失败",
                               stage="audio", item=a_item)

            if not line_files:
                continue

            shot_audio = audio_dir / (f"shot_{idx:02d}.mp3")
            if any_new or not shot_audio.exists():
                tts_mod.concat_audio(line_files, shot_audio)
            total = sum(line_durs)
            shot["_duration"] = total

            subs = shots_mod.build_sub_shots(shot, total,
                                             line_durations=line_durs)
            if subs:
                shot["sub_shots"] = subs

            all_files.append(shot_audio)
            cursor += total

        if not all_files:
            raise RuntimeError("没有任何可用配音")

        full = audio_dir / "full.mp3"
        if any_new or not full.exists():
            full = tts_mod.concat_audio(all_files, full) if any_new else full
        ok_full, _ = integrity.validate_audio(full) if full.exists() else (False, "")
        if not ok_full:
            full = tts_mod.concat_audio(all_files, audio_dir / "full.mp3")

        # 字幕：已有且没新配音就复用
        srt = self.chapter_dir / (f"chapter_{self.chapter:03d}.srt")
        if any_new or not srt.exists():
            entries, cur = [], 0.0
            for shot in script.get("shots") or []:
                for sub in shot.get("sub_shots") or []:
                    d = float(sub.get("duration") or 0)
                    entries.append((cur, cur + d, sub.get("display") or ""))
                    cur += d
            srt = tts_mod.build_srt(entries, srt)
            n_subs = len(entries)
        else:
            n_subs = -1

        # 回写剧本（含 _duration / sub_shots）——内容没变就不写，
        # 否则 mtime 变新会让初剪误判"输入已变"而重渲染
        script_path = self.chapter_dir / "script.json"
        new_text = json.dumps(script, ensure_ascii=False, indent=2)
        old_text = ""
        if script_path.exists():
            try:
                old_text = script_path.read_text(encoding="utf-8")
            except Exception:  # noqa: BLE001
                old_text = ""
        if _normalize(old_text) != _normalize(new_text):
            atomic.atomic_write_text(script_path, new_text)

        print(f'[编排] 配音 {cursor:.1f}s，{n_subs if n_subs >= 0 else 0} 条字幕{"" if any_new else "（全部复用）"}')
        if pa is not None:
            pa.finish_stage(self.job_id, "audio", ok=True)
            pa.log(self.job_id, f"配音完成，总长 {cursor:.1f} 秒",
                   stage="audio")
        return {"audio": full, "srt": srt}

    # ---------------- BGM ----------------
    def _stage_bgm(self, script):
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
                        amount=float(getattr(res.cost, "yuan", 0) or 0))
            # 完成追踪
            if pb is not None:
                pb.finish_item(self.job_id, "bgm", "bgm", ok=True,
                               cost=float(getattr(res.cost, "yuan", 0) or 0),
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
                pb.log(self.job_id, f"背景音乐失败：{str(exc)[:60]}",
                       stage="bgm", item="bgm")
                pb.finish_stage(self.job_id, "bgm", ok=False,
                                error=str(exc)[:200])
            self._record("bgm", bp.name, Cost.zero(), status="degraded",
                         msg=str(exc)[:120], elapsed=time.time() - t0)
            print(f"[编排] BGM 失败，跳过：{exc}")
            return {"bgm": None}
