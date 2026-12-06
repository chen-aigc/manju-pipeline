# -*- coding: utf-8 -*-
"""出图阶段（含一致性审计）。

_stage_image 是全管线最长的单个方法：分镜、参考图、重试、
切头检测、失败降级都在里面。审计方法读的是出图结果，所以同文件。"""

import json
import time
from .. import atomic, integrity, state
from ..cost import Cost
from ... import config
from ...plugins import base as pbase


class StagesImageMixin:
    # ---------------- 出图 ----------------
    def _stage_image(self, script):
        if not script:
            raise RuntimeError("没有剧本")

        # 先确保角色定妆照齐全（首跑时自动生成）
        self._ensure_char_refs(script)

        ip = self.p("image")
        if hasattr(ip, "bind"):
            ip.bind(self.chapter_dir / "manual" / "images")

        images = self.chapter_dir / "images"
        all_shots = script.get("shots") or []
        total = len(all_shots)

        # 进度追踪
        prog = self._prog()
        if prog is not None:
            prog.start_stage(self.job_id, "image", total=total, label="出图")
            # 先把所有细项登记为 pending，前端能看到全貌
            for s in all_shots:
                prog.ensure_item(self.job_id, "image",
                                 f'shot_{int(s["index"]):03d}',
                                 label=f'第{int(s["index"])}镜 {s.get("shot_type") or ""}')

        # 熔断器：连续失败或花费超限就中止，别把钱继续扔进去
        from ..circuit import CircuitBreaker
        cb = CircuitBreaker("出图")

        for shot in all_shots:
            idx = int(shot["index"])
            out = images / (f"shot_{idx:02d}.png")
            key = f"image_{idx:02d}"
            item_key = f"shot_{idx:03d}"

            # 已完成且有效 → 跳过
            if self.state.is_done(key) and out.exists():
                ok, _ = integrity.validate_image(out)
                if ok:
                    if prog is not None:
                        prog.skip_item(self.job_id, "image", item_key,
                                       reason="已完成")
                    continue

            # 人工图优先
            manual = self._find_manual("images", idx, (".png", ".jpg"))
            if manual is not None:
                # 先复制过去再校验（校验要读目标文件）
                atomic.atomic_copy(manual, out)
                ok, why = integrity.validate_image(out)
                if not ok:
                    print(f"[人工] 镜 {idx:02d} 人工图无效（{why}），改为自动生成")
                    self._todo("image", idx,
                               f"人工图无效：{why}",
                               {"manual": str(manual), "out": str(out)})
                    try:
                        out.unlink()
                    except Exception:  # noqa: BLE001
                        pass
                    # 继续往下走，走自动生成
                else:
                    self.state.set_item(key, state.ItemStatus.OK,
                                        path=str(out), note="人工图")
                    self._record("image", "manual", Cost.zero(),
                                 shot=idx, elapsed=0, images=1)

                    # 人工图顺便登记为角色定妆照（最标准的参考）
                    try:
                        self._promote_manual_ref(shot, out)
                    except Exception:  # noqa: BLE001
                        pass

                    if prog is not None:
                        prog.skip_item(self.job_id, "image", item_key,
                                       reason="人工图")
                    continue

            # 开始出图
            if prog is not None:
                prog.start_item(self.job_id, "image", item_key,
                                label=f'第{idx}镜 {shot.get("shot_type") or ""}')
                prog.log(self.job_id, f"出图 第{idx}镜 开始",
                         stage="image", item=item_key)

            seed = None
            roles = shot.get("characters") or []
            if roles:
                seed = self.memory.get_seed(roles[0])
                if seed is None:
                    ch, _ = self.memory.ensure_character(roles[0])
                    seed = ch["seed"]
                    self.memory.save()

            st = str(shot.get("shot_type") or "")
            need_head = bool(roles) and st not in ("死物", "空镜", "特写")

            from ... import image_gen
            # 提示词构建器要跟模型匹配，不能一套用到黑。
            #
            # build_prompts      ：SD1.5 用。带 (male:1.4)/(flat chest) 这类权重 hack，
            #                      靠堆权重把构图掰过来；CLIP 上限 77 token，
            #                      所以词都压得很短、还会重复（同一句里「雪」出现三次）。
            # build_prompts_sdxl ：SDXL 用。自然语言短句、不加权重，
            #                      因为 SDXL 的文本编码器对权重不敏感、对语序敏感。
            #
            # 之前 SDXL 也用 build_prompts，实测后果：
            #   · 「雪」被加权重复 → 满屏暴雪把人物糊掉
            #   · (flat chest)/(adam apple) 这类 SD1.5 hack 在 SDXL 上会画歪人体
            is_sdxl = getattr(config, "IMAGE_MODEL", "sd15") == "sdxl"
            if is_sdxl:
                pos, neg = image_gen.build_prompts_sdxl(shot)
            else:
                pos, neg = image_gen.build_prompts(shot, self.memory)

            # 全局画风后缀（IMAGE_STYLE_SUFFIX / IMAGE_STYLE_SUFFIX_EN）
            #
            # ⚠️ 中文必须先翻译再拼。默认配置里这串是中文
            # （「中国水墨画风格，宣纸质感，水墨笔触明显…」），直接拼的后果：
            #   · SD1.5：靠 hanfuSong LoRA 出风格，中文只是白占 token，影响小
            #   · SDXL ：没有对应 LoRA，中文 token 变成噪声，
            #            实测画面直接崩成红绿撞色 / 满屏纸纹颗粒
            #
            # SDXL 走 build_prompts_sdxl 时它已经自带画风尾缀（STYLE_TAIL_SDXL），
            # 所以只在用户显式配了英文画风（IMAGE_STYLE_SUFFIX_EN）时才再追加，
            # 避免双重风格词互相打架。
            style_en = (getattr(config, "IMAGE_STYLE_SUFFIX_EN", "") or "").strip()
            if not style_en and not is_sdxl:
                style_en = image_gen.translate_style(
                    getattr(config, "IMAGE_STYLE_SUFFIX", ""))
            if style_en and style_en not in pos:
                pos = f'{pos.rstrip("，,。. ")}，{style_en}'

            # 场景色调统一（剧本里的 scenes 字段）
            try:
                from ..scene_style import build_scene_clause
                clause = build_scene_clause(script, shot)
                if clause:
                    # 同样要保证是英文：中文色温/光线词对模型是噪声
                    if any(ord(c) > 127 for c in clause):
                        clause = image_gen.zh_to_en(clause).strip()
                if clause and clause not in pos:
                    pos = f'{pos.rstrip("，,。. ")}，{clause}'
            except Exception:  # noqa: BLE001
                pass

            # 剧情连贯：把上一镜的状态拼进提示词
            if self.story_hooks is not None:
                try:
                    pos, hook_warns = self.story_hooks.enrich_prompt(shot, pos)
                    if hook_warns:
                        for w in hook_warns:
                            print(f"[剧情] 镜 {idx:02d}: {w}")
                except Exception as exc:  # noqa: BLE001
                    print(f"[剧情] 状态继承失败（继续）：{exc}")

            # 角色参考图（定妆照）
            #
            # 两条路：
            #   ① 豆包/云端插件：直接把图作为 ref_image 参数传进去（走 image 字段）
            #   ② ComfyUI：上传到其输入目录，用 IP-Adapter 锁脸
            ref_used = False
            ref_image_path = None

            if roles:
                # 收集该镜头所有角色的参考图（最多 3 张，避免提示混乱）
                #
                # 优先用三视图拼图：正面+侧面+背面拼成一张，
                # 信息量是单张的三倍，但只占一个参考图名额。
                # 实测一致度：单张 70% → 严格三视图 85%。
                # 没有三视图的角色退回单张定妆照。
                cand_paths = []
                for rname in roles:
                    p = None
                    if getattr(config, "CHAR_SHEET", True):
                        try:
                            from ..char_views import get_or_build_sheet
                            # 三视图和定妆照放在同一个目录（chapter_dir/characters）
                            p = get_or_build_sheet(self.chapter_dir / "characters",
                                                   rname)
                            if p:
                                print(f"[三视图] {rname} 使用三视图拼图")
                        except Exception as exc:  # noqa: BLE001
                            print(f"[三视图] {rname} 拼图失败（退回单张）：{exc}")
                            p = None
                    if not p:
                        p = self._char_ref_path(rname)
                    if p and p not in cand_paths:
                        cand_paths.append(p)

                cand_paths = cand_paths[:3]

                # ---- 画面延续：把上一镜成品图也作为参考 ----
                # 定妆照锁的是「这个人长什么样」，上一镜锁的是
                # 「这一刻他在哪、什么姿态、什么光」。
                # 两者叠加，镜与镜之间才不会像各自独立生成的幻灯片。
                prev_img = None
                if getattr(config, "SHOT_CARRY_OVER", True):
                    try:
                        prev_img = self.story_hooks.prev_shot_image(shot)
                        if prev_img and prev_img not in cand_paths:
                            cand_paths.append(prev_img)
                            print(f"[延续] 镜 {idx:02d} 带上上一镜画面")
                    except Exception as exc:  # noqa: BLE001
                        print(f"[延续] 取上一镜失败（继续）：{exc}")
                        prev_img = None

                # ---- 场景锚点：把同场景第一镜也带上，锁住环境 ----
                # 只传上一镜的话，隔了几个镜头的场景会慢慢漂移
                # （墙变石墙、纸窗变木格窗）。锚点把环境拽回原貌。
                anchor_img = None
                if getattr(config, "SCENE_ANCHOR_REF", True):
                    try:
                        anchor_img = self.story_hooks.scene_anchor_image(shot)
                        if (anchor_img and anchor_img not in cand_paths
                                and anchor_img != prev_img):
                            cand_paths.append(anchor_img)
                            print(f"[锚点] 镜 {idx:02d} 带上场景锚点图")
                    except Exception as exc:  # noqa: BLE001
                        print(f"[锚点] 取场景锚点失败（继续）：{exc}")
                        anchor_img = None

                if cand_paths:
                    ref_image_path = (cand_paths[0] if len(cand_paths) == 1
                                      else cand_paths)

                    # 云端插件：直接传路径（单张或多张）
                    if getattr(ip, "name", "") in ("doubao", "openai_image"):
                        ref_used = True
                    else:
                        # 本地 ComfyUI：只上传第一张
                        try:
                            from ... import image_gen as _ig
                            _ig.upload_reference(cand_paths[0], "ref.png")
                            ref_used = True
                            ref_image_path = cand_paths[0]
                        except Exception as exc:  # noqa: BLE001
                            print(f"[编排] 参考图上传失败（继续）：{exc}")
                            ref_used = False

            ip.config.update({
                "out_path": out, "shot_index": idx,
                "require_head": need_head,
                "max_retry": getattr(config, "IMAGE_MAX_RETRY", 6),
                "use_ref": ref_used,
            })

            t0 = time.time()
            try:
                res = ip.generate(pos, neg, seed,
                                  config.image_gen_size(),
                                  ref_image=(ref_image_path
                                             if ref_used and ref_image_path
                                             else None),
                                  keep_seed_on_retry=bool(roles) and not ref_used)
                ok, why = integrity.validate_image(out)
                if not ok:
                    raise pbase.ProviderError(f"出图校验失败：{why}",
                                              provider=ip.name)
                self.state.set_item(key, state.ItemStatus.OK, path=str(out),
                                    seed=res.seed, attempts=res.attempts)
                self._record("image", ip.name, res.cost, shot=idx,
                             elapsed=time.time() - t0,
                             images=1, model=getattr(ip, "model_name", "") or "",
                             usage=getattr(res, "usage", None))
                self._spend("image", shot_idx=idx,
                            amount=float(getattr(res.cost, "yuan", 0) or 0))
                # 成功：清零连续失败计数，并累加本阶段花费
                cb.success()
                cb.add_cost(float(getattr(res.cost, "yuan", 0) or 0))

                # 一致性检查 + 剧情状态记录
                if self.story_hooks is not None:
                    try:
                        chk = self.story_hooks.record_and_check(
                            shot, out,
                            state=self._infer_story_state(shot))
                        if chk.get("level") in ("WARN", "FAIL"):
                            print(f'[一致] 镜 {idx:02d}: {chk["level"]}')
                            for item in chk.get("consistency") or []:
                                for n in item.get("notes") or []:
                                    print(f"         {n}")
                            self._record("image", ip.name, Cost.zero(),
                                         shot=idx, status="degraded",
                                         msg=f'一致性 {chk["level"]}')
                    except Exception as exc:  # noqa: BLE001
                        print(f"[一致] 检查失败（继续）：{exc}")

                # 进度：完成
                if prog is not None:
                    prog.finish_item(
                        self.job_id, "image", item_key,
                        ok=True,
                        cost=float(getattr(res.cost, "yuan", 0) or 0),
                        elapsed=time.time() - t0,
                        detail={"seed": res.seed, "attempts": res.attempts,
                                "provider": ip.name,
                                "path": str(out)})
                    prog.log(self.job_id, f"出图 第{idx}镜 完成",
                             stage="image", item=item_key)
            except Exception as exc:  # noqa: BLE001
                self.state.set_item(key, state.ItemStatus.FAILED,
                                    error=str(exc)[:200])
                self._record("image", ip.name, Cost.unknown(0, 325), shot=idx,
                             status="failed", msg=str(exc)[:120],
                             elapsed=time.time() - t0)
                self._todo("image", idx, str(exc)[:200],
                           {"prompt": pos, "out": str(out)})
                # 失败：连续失败达到阈值会抛 CircuitOpen，中止整个阶段
                cb.fail(str(exc))
                # 失败也可能已经花钱（比如 API 返回错误但计费）
                self._spend("image", shot_idx=idx, amount=0.0)
                if prog is not None:
                    prog.finish_item(
                        self.job_id, "image", item_key,
                        ok=False, elapsed=time.time() - t0,
                        error=str(exc)[:200])
                    prog.log(self.job_id, f"出图 第{idx}镜 失败：{str(exc)[:60]}",
                             stage="image", item=item_key)

        if prog is not None:
            prog.finish_stage(self.job_id, "image", ok=True)

        # 一致性汇总：跑完出图后自动审核一次并写报告
        self._run_consistency_audit(script)

        # 自动修复：发现离群镜头用定妆照重做（默认关闭，AUTO_FIX_OUTLIERS=1 开）
        try:
            from ..auto_fix import audit_and_fix
            fix = audit_and_fix(self, script, max_rounds=1,
                                threshold="WARN")
            if fix.get("redo"):
                print(f'[一致] 自动重做了 {fix["redo"]} 个离群镜头')
                # 重做后再审一次，更新报告
                self._run_consistency_audit(script)
        except Exception as exc:  # noqa: BLE001
            print(f"[一致] 自动修复失败（继续）：{exc}")

        print(f"[编排] 出图 {total} 个镜头")

    # ---------------- 一致性汇总审核 ----------------
    def _run_consistency_audit(self, script):
        """出图完成后跑一次整集审核，把结果写进 consistency_report.json。

        这不是可选项：每集都要留一份质量报告，
        否则"哪几张离群"这件事每次都要重新算。
        """
        try:
            from ..consistency import ConsistencyChecker

            img_dir = self.chapter_dir / "images"
            shots = []
            for s in (script.get("shots") or []):
                idx = int(s["index"])
                p = img_dir / (f"shot_{idx:02d}.png")
                if p.exists():
                    shots.append({"id": f"shot_{idx:02d}", "path": str(p)})

            if len(shots) < 2:
                print("[一致] 镜头不足 2 个，跳过整集审核")
                return None

            ck = ConsistencyChecker(None)
            report = ck.audit_batch(shots, mode="relative")

            rp = self.chapter_dir / "consistency_report.json"
            atomic.atomic_write_text(
                rp,
                json.dumps(report.to_dict(), ensure_ascii=False, indent=2))

            st = report.stats()
            print(f'[一致] 整集审核完成：OK={st.get("OK", 0)} WARN={st.get("WARN", 0)} FAIL={st.get("FAIL", 0)} → {rp.name}')

            # 记到日志
            if self.on_stage is not None:
                try:
                    self._record("image", "consistency", Cost.zero(),
                                 status="degraded" if st.get("FAIL") else "ok",
                                 msg=f'OK={st.get("OK", 0)} WARN={st.get("WARN", 0)} FAIL={st.get("FAIL", 0)}')
                except Exception:  # noqa: BLE001
                    pass

            # 再跑一次「批内聚类」离群检测：
            # 像素指纹比的是整体明暗结构，换个相似构图的人也能过；
            # 聚类比的是「这一镜和大家像不像」，能发现人物整体不对劲。
            # 两者互补，缺一个都会漏。
            self._run_cluster_audit(script)
            return report
        except Exception as exc:  # noqa: BLE001
            print(f"[一致] 整集审核失败（继续）：{exc}")
            return None

    def _run_cluster_audit(self, script):
        """按角色把同一角色的镜头聚成一批，找平均相似度明显偏低的那几镜。

        为什么不和定妆照比：
            实测 CLIP 同一人 0.92 / 不同人 0.79，差距只有 0.13，
            而生成图对两个人的相似度几乎一样——拿基准比，阈值定在哪都是错的。
            批内比是相对判断，不需要知道「标准的那个长什么样」。

        结果写进 cluster_audit.json，不阻断流程。
        """
        if not getattr(config, "CLUSTER_AUDIT", True):
            return None

        try:
            from ..cluster_audit import ClusterAuditor

            img_dir = self.chapter_dir / "images"
            au = ClusterAuditor(self.chapter_dir)

            for s in (script.get("shots") or []):
                idx = int(s.get("index") or 0)
                p = img_dir / (f"shot_{idx:02d}.png")
                if not p.exists():
                    continue
                chars = s.get("characters") or []
                if isinstance(chars, str):
                    chars = [c.strip() for c in chars.split(",") if c.strip()]
                for name in chars:
                    au.add(name, p, shot=idx)

            if not au.groups:
                return None

            report = au.audit(
                sigma=getattr(config, "CLUSTER_AUDIT_SIGMA", 2.5),
                min_group=getattr(config, "CLUSTER_AUDIT_MIN_GROUP", 3),
                absolute_floor=getattr(config, "CLUSTER_AUDIT_FLOOR", 0.75))
            rp = au.write_report(report, name="cluster_audit.json")

            total = report.get("total_outliers", 0)
            if total:
                print(f"[聚类] 疑似离群 {total} 镜 → {rp.name}")
                for name, res in (report.get("characters") or {}).items():
                    for o in res.get("outliers") or []:
                        print(f'        {name} {o["label"]}（平均相似度 {o["avg_sim"]:.3f}）')
            else:
                print(f"[聚类] 无明显离群 → {rp.name}")
            return report
        except Exception as exc:  # noqa: BLE001
            print(f"[聚类] 离群检测失败（继续）：{exc}")
            return None
