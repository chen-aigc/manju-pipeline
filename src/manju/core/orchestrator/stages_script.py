# -*- coding: utf-8 -*-
"""剧本阶段：写/改剧本、角色参考图、故事状态推断。

状态推断放这里是因为它读的是剧本里的人和剧情，
输出给后面的出图/出视频用（伤痕、服装要跨镜保持）。"""

import json
import shutil
import time
from pathlib import Path
from .. import atomic, integrity, state
from ... import config


class StagesScriptMixin:
    # ---------------- 剧本 ----------------
    def _stage_script(self, _):
        prog = self._prog()
        if prog is not None:
            prog.start_stage(self.job_id, "script", total=1, label="剧本")
            prog.ensure_item(self.job_id, "script", "script", label="分镜脚本")

        sp = self.p("script")
        sp.bind(self.chapter_dir) if hasattr(sp, "bind") else None

        existing = self.chapter_dir / "script.json"

        # 复用策略：
        #   1. resume=True  → 总是复用已有剧本
        #   2. 没传 source_text（用户没写新剧情）→ 也复用，
        #      避免花钱重新生成一个无关的剧本
        #   3. 用户明确写了一段剧情 → 重新生成
        has_user_text = bool((self.source_text or "").strip())
        should_reuse = self.resume or not has_user_text

        if should_reuse and existing.exists():
            ok, why = integrity.validate_json(existing, required=["shots"])
            if ok:
                print(f"[编排] 复用已有剧本 {existing.name}")
                data = json.loads(existing.read_text(encoding="utf-8"))
                self.state.set_item("script", state.ItemStatus.OK,
                                    path=str(existing))
                if prog is not None:
                    prog.skip_item(self.job_id, "script", "script",
                                   reason="复用已有剧本")
                    prog.finish_stage(self.job_id, "script", ok=True)
                return data
            print(f"[编排] 剧本损坏（{why}），重新生成")
            atomic.quarantine(existing, self.chapter_dir)

        if prog is not None:
            prog.start_item(self.job_id, "script", "script", label="分镜脚本")
            prog.log(self.job_id, "生成分镜脚本", stage="script",
                     item="script")

        ## 按流水线自动归档旧剧本（防止重新生成覆盖掉好版本）
        try:
            from ..versioning import FileVersions
            FileVersions(existing).archive(
                reason="重新生成前备份", source=sp.name)
        except Exception:  # noqa: BLE001
            pass

        t0 = time.time()
        res = sp.generate(self.source_text or "自动生成", self.memory,
                          self.chapter, self.target_shots)
        data = res.data
        data.setdefault("chapter", self.chapter)

        # 补 index
        for i, s in enumerate(data.get("shots") or [], 1):
            s.setdefault("index", i)

        atomic.atomic_write_text(
            existing, json.dumps(data, ensure_ascii=False, indent=2))

        self._record("script", sp.name, res.cost, elapsed=time.time() - t0)
        self._spend("script", shot_idx=None,
                    amount=float(getattr(res.cost, "yuan", 0) or 0))
        self.state.set_item("script", state.ItemStatus.OK, path=str(existing))
        try:
            self.memory.set_plot(chapter=self.chapter,
                                 progress=data.get("summary", "")[:200])
            if data.get("summary"):
                self.memory.add_summary(f'第{self.chapter}章：{data["summary"][:120]}')
            self.memory.save()
        except Exception:  # noqa: BLE001
            pass

        if prog is not None:
            n_shots = len(data.get("shots") or [])
            prog.finish_item(self.job_id, "script", "script", ok=True,
                             cost=float(getattr(res.cost, "yuan", 0) or 0),
                             elapsed=time.time() - t0,
                             detail={"shots": n_shots, "provider": sp.name})
            prog.log(self.job_id, f"分镜脚本完成（{n_shots} 镜）",
                     stage="script", item="script")
            prog.finish_stage(self.job_id, "script", ok=True)
        return data

    def _promote_manual_ref(self, shot, img_path):
        """把人工图登记为角色定妆照。

        只在两种情况登记：
            1. 该镜头只有一个角色
            2. 该角色还没有定妆照
        """
        roles = [str(r) for r in (shot.get("characters") or []) if r]
        if not roles:
            return

        chars_dir = self.chapter_dir / "characters"
        chars_dir.mkdir(parents=True, exist_ok=True)

        for rname in roles:
            dst = chars_dir / (self._safe_name(rname) + ".png")
            if dst.exists() and dst.stat().st_size > 1024:
                continue          # 已经有定妆照，不覆盖
            if len(roles) > 1:
                continue          # 双人镜头不确定是谁，跳过
            shutil.copy2(img_path, dst)
            print(f"[定妆照] 用人工图登记角色「{rname}」")
            return

    # ---------------- 角色定妆照 ----------------
    def _char_ref_path(self, role):
        """取某角色的定妆照路径。

        查找顺序：
            1. chapter_dir/characters/<角色名>.png    （项目内自动生成）
            2. assets/characters/<角色名>.png          （全局素材库）
            3. memory 里记录的 ref_image 路径
        """
        role = str(role or "").strip()
        if not role:
            return None

        # 1. 项目内定妆照
        d = self.chapter_dir / "characters"
        for ext in (".png", ".jpg", ".jpeg"):
            p = d / (self._safe_name(role) + ext)
            if p.exists() and p.stat().st_size > 1024:
                return p

        # 2. 全局素材库
        try:
            g = Path(config.ASSETS_DIR) / "characters"
            for ext in (".png", ".jpg", ".jpeg"):
                p = g / (self._safe_name(role) + ext)
                if p.exists() and p.stat().st_size > 1024:
                    return p
        except Exception:  # noqa: BLE001
            pass

        # 3. memory 记录
        try:
            ch = self.memory.get_character(role)
            cand = str((ch or {}).get("ref_image") or "")
            if cand and Path(cand).exists():
                return Path(cand)
        except Exception:  # noqa: BLE001
            pass

        return None

    def _ensure_char_refs(self, script):
        """确保剧本里所有角色都有定妆照（首跑时自动生成）。"""
        if not getattr(config, "AUTO_CHAR_REF", True):
            return

        try:
            from ..characters import CharacterBook

            chars_dir = self.chapter_dir / "characters"
            chars_dir.mkdir(parents=True, exist_ok=True)

            style = getattr(config, "IMAGE_STYLE_SUFFIX", "") or ""
            book = CharacterBook(self.chapter_dir, self.p("image"), style)

            roles = CharacterBook._collect_roles(script)
            missing = [r for r in roles if not book.has(r)]
            if not missing:
                return

            print(f'[定妆照] 缺少 {len(missing)} 个角色的定妆照，开始生成：{", ".join(missing)}')

            # 临时把输出目录指到定妆照目录
            ip = self.p("image")
            old_out = (ip.config or {}).get("out_path")
            old_shot = (ip.config or {}).get("shot_index")

            try:
                for rname in missing:
                    desc = roles.get(rname, "")
                    out = chars_dir / (book._safe(rname) + ".png")
                    ip.config.update({"out_path": str(out), "shot_index": 0})
                    r = book.ensure(rname, desc)
                    print(f'  {"✅" if r else "❌"} {rname}')
            finally:
                ip.config.update({
                    "out_path": old_out or "",
                    "shot_index": old_shot if old_shot is not None else 0,
                })
        except Exception as exc:  # noqa: BLE001
            print(f"[定妆照] 生成失败（继续）：{exc}")

    # ---------------- 剧情状态推断 ----------------
    def _infer_story_state(self, shot):
        """从分镜数据推断这一镜的角色状态。

        优先级：
            1. 分镜里显式的 story_state 字段（完整覆盖）
            2. 分镜里的 character_state 字段（剧本生成时写入，最常用）
            3. 分镜里的显式字段（clothing / wounds / dirt / hair_state / emotion）
            4. memory 里角色的 look / appearance
            5. 从分镜的角色描述文本里提取关键词
        """
        explicit = shot.get("story_state")
        if isinstance(explicit, dict):
            return explicit

        roles = shot.get("characters") or []
        if isinstance(roles, str):
            roles = [c.strip() for c in roles.split(",") if c.strip()]

        # 空镜也要记录（场景/光线/时间），只是没有角色状态
        if not roles:
            scene = shot.get("scene") or ""
            light = shot.get("light") or ""
            tday = shot.get("time_of_day") or ""
            if not (scene or light or tday):
                return None
            return {
                "characters": {},
                "scene": scene,
                "light": light,
                "time_of_day": tday,
                "location": shot.get("location") or "",
                "events": shot.get("events") or [],
                "empty": True,
            }

        # 剧本生成的逐角色状态（最准确）
        shot_cs = shot.get("character_state") or {}

        # 备选：从整镜描述里找服装关键词
        cn_fields = ("image_prompt", "image_prompt_cn", "action",
                     "description", "scene")
        desc = " ".join(str(shot.get(f) or "") for f in cn_fields)
        fallback_clothing = self._extract_clothing(desc)

        # 情绪：剧本字段优先
        shot_emotion = shot.get("emotion") or ""

        chars = {}
        for name in roles:
            st = {}

            # 1) 剧本给的逐角色状态（最高优先级）
            cs = shot_cs.get(name) if isinstance(shot_cs, dict) else None
            if isinstance(cs, dict):
                for f in ("clothing", "wounds", "dirt",
                          "hair_state", "emotion"):
                    v = cs.get(f)
                    if v not in (None, "", []):
                        st[f] = v

            # 2) 角色外观（来自 memory）
            if not st.get("clothing"):
                try:
                    ch = self.memory.get_character(name) or {}
                    look = ch.get("look") or ch.get("appearance") or ""
                    if look:
                        st["clothing"] = str(look)
                except Exception:  # noqa: BLE001
                    pass

            # 3) 分镜里显式给的字段
            for f in ("clothing", "wounds", "dirt", "hair_state", "emotion"):
                v = shot.get(f) or shot.get(f"{name}_{f}")
                if v and not st.get(f):
                    st[f] = v

            # 4) 兜底：从描述里提取
            if not st.get("clothing") and fallback_clothing:
                st["clothing"] = fallback_clothing
            if not st.get("emotion") and shot_emotion:
                st["emotion"] = shot_emotion

            # 5) 还是空就记占位
            if not st.get("clothing"):
                st["clothing"] = "（未指定）"

            if st:
                chars[name] = st

        if not chars:
            return None

        return {
            "characters": chars,
            "scene": shot.get("scene") or "",
            "light": shot.get("light") or "",
            "time_of_day": shot.get("time_of_day") or "",
            "location": shot.get("location") or "",
            "events": shot.get("events") or [],
        }

    def _extract_clothing(self, text):
        """从描述文本里找服装关键词。"""
        if not text:
            return ""
        hits = [w for w in self.CLOTHING_WORDS if w in text]
        return "/".join(dict.fromkeys(hits)) if hits else ""
