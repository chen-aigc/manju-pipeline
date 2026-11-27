# -*- coding: utf-8 -*-
"""把状态追踪和一致性检查接进管线。

提供两个钩子：
    before_shot(shot, story_state)  → 生成前，把上一镜状态拼进提示词
    after_shot(shot, story_state)   → 生成后，记录状态 + 检查一致性

用法（在 orchestrator 或 pipeline 里调用）：
    from manju.core.story_hooks import StoryHooks

    hooks = StoryHooks(chapter_dir, chars_dir)
    prompt = hooks.enrich_prompt(shot, base_prompt)   # 生成前
    result = hooks.record_and_check(shot, img_path, state)  # 生成后
"""
import json
from pathlib import Path

from .story_state import StoryState
from .consistency import ConsistencyChecker


class StoryHooks:
    """剧情连贯的挂钩。

    Args:
        chapter_dir:  chapter_001 目录
        chars_dir:    角色定妆照目录（用于一致性检查的基准）
    """

    def __init__(self, chapter_dir, chars_dir=None, enabled=True):
        self.chapter_dir = Path(chapter_dir)
        self.chars_dir = Path(chars_dir) if chars_dir else None
        self.enabled = enabled

        self.state_path = self.chapter_dir / "story_state.json"
        self.rules_path = self.chapter_dir / "state_rules.json"
        self.report_path = self.chapter_dir / "consistency_report.json"

        self.state = StoryState(self.state_path, self.rules_path)
        self._checkers = {}    # 角色名 → ConsistencyChecker

    # ---------------- 基准图 ----------------
    def _portrait_for(self, char_name):
        """找角色的定妆照路径。"""
        if not (self.chars_dir and self.chars_dir.exists()):
            return None
        candidates = []
        for pat in (f"{char_name}_*.png", f"{char_name}_*.jpg"):
            candidates.extend(sorted(self.chars_dir.glob(pat)))
        sub = self.chars_dir / char_name
        if sub.exists():
            candidates.extend(sorted(sub.glob("*.png")))
            candidates.extend(sorted(sub.glob("*.jpg")))
        return candidates[0] if candidates else None

    def _checker_for(self, char_name):
        """按角色取（缓存的）检查器。"""
        if char_name in self._checkers:
            return self._checkers[char_name]

        ref = self._portrait_for(char_name)
        ck = ConsistencyChecker(ref if ref and ref.exists() else None)
        self._checkers[char_name] = ck
        return ck

    def _visual_memory(self):
        """惰性创建视觉记忆库（没装模型就返回 None）。

        两套检测器并存，按内容类型选：

            水墨 / 国漫          → 两套都不启用
                实测 CLIP：同一人 0.92 / 不同人 0.79，只差 0.13
                实测 ArcFace：不同人也有 0.50，且月白_2/双人图检不出人脸
                原因：风格化把「脸」的特征抹掉了，两个模型都不是为此训练的。
                这一层对风格化内容无效，退回「定妆照参考图 + 像素指纹」。

            真人 / 写实短剧      → 启用 ArcFace
                ArcFace 训练数据就是真人照片，这正是它的主场。
        """
        if getattr(self, "_vm_visual", "unset") != "unset":
            return self._vm_visual

        self._vm_visual = None
        try:
            from .. import config
            if not getattr(config, "VL_CHECK_ENABLED", True):
                return None

            # 环境变量 VISUAL_CHECK_MODE 决定用哪套：
            #   auto（默认）→ 按 FACE_CHECK_ENABLED 判断
            #   face        → 强制 ArcFace
            #   clip        → 强制 CLIP
            #   off         → 关闭
            mode = str(getattr(config, "VISUAL_CHECK_MODE", "auto")).lower()

            if mode == "off":
                return None
            if mode == "face":
                use_face = True
            elif mode == "clip":
                use_face = False
            else:  # auto
                use_face = bool(getattr(config, "FACE_CHECK_ENABLED", False))

            if not self.chars_dir:
                return None

            if use_face:
                from .face_memory import FaceIdentityMemory, available
                if not available():
                    return None
                self._vm_visual = FaceIdentityMemory(self.chars_dir)
            else:
                from .visual_memory import CharacterVisualMemory, available
                if not available():
                    return None
                self._vm_visual = CharacterVisualMemory(self.chars_dir)
        except Exception as exc:  # noqa: BLE001
            print(f"[视觉记忆] 不可用（退回像素指纹）：{exc}")
            self._vm_visual = None
        return self._vm_visual

    # ---------------- 生成前：拼提示词 ----------------
    def enrich_prompt(self, shot, base_prompt, extra_events=None):
        """把上一镜的状态拼进这一镜的提示词。

        Args:
            shot:         分镜 dict，含 index / shot_type / characters
            base_prompt:  原本的提示词
            extra_events: 这一镜发生的事件

        Returns:
            (enriched_prompt, warnings)
        """
        if not self.enabled:
            return base_prompt, []

        sid = shot.get("id") or f'shot_{int(shot.get("index", 0)):03d}'
        chars = shot.get("characters") or []
        if isinstance(chars, str):
            chars = [c.strip() for c in chars.split(",") if c.strip()]

        addon, warns = self.state.build_prompt(
            sid, chars, extra_events=extra_events)

        if not addon:
            return base_prompt, warns

        enriched = "%s\n\n【延续上一镜的状态】%s" % (base_prompt, addon)
        return enriched, warns

    # ---------------- 生成后：记录 + 检查 ----------------
    def record_and_check(self, shot, img_path, state=None, events=None):
        """记录这一镜的状态，并做一致性检查。

        Args:
            shot:     分镜 dict
            img_path: 生成的图片路径
            state:    这一镜的状态（dict），不传则自动从 shot 推断
            events:   这一镜发生的事件

        Returns:
            dict: {"consistency": [...], "recorded": bool, "level": "OK"/...}
        """
        if not self.enabled:
            return {"consistency": [], "recorded": False, "level": "OK"}

        sid = shot.get("id") or f'shot_{int(shot.get("index", 0)):03d}'
        chars = shot.get("characters") or []
        if isinstance(chars, str):
            chars = [c.strip() for c in chars.split(",") if c.strip()]

        # 1. 一致性检查
        results = []
        worst = "OK"
        for name in chars:
            ck = self._checker_for(name)
            if ck.ref_fp is None:
                continue
            r = ck.check_shot(sid, img_path)
            results.append(r.to_dict())
            if r.level == "FAIL":
                worst = "FAIL"
            elif r.level == "WARN" and worst == "OK":
                worst = "WARN"

        # 1.5 视觉向量校验：这张图「像不像这个人」
        # 像素指纹比的是明暗结构，换个人但构图一样也能过；
        # 1.5 视觉向量校验：这张图「像不像这个人」
        # 像素指纹比的是明暗结构，换个人但构图一样也能过；
        # 向量比对的是语义/身份，能抓出「画出来的是别人」。
        #
        # 两套检测器的阈值不同（余弦分布不同），分别取配置：
        #   ArcFace（真人）  默认 0.45 / 0.32，是官方常用值
        #   CLIP（风格化）   默认 0.75 / 0.65
        vm = self._visual_memory()
        if vm is not None and chars:
            try:
                from .. import config
                is_face = type(vm).__name__ == "FaceIdentityMemory"
                warn = getattr(config,
                               "FACE_SIM_WARN" if is_face else "VL_SIM_WARN",
                               0.45 if is_face else 0.75)
                fail = getattr(config,
                               "FACE_SIM_FAIL" if is_face else "VL_SIM_FAIL",
                               0.32 if is_face else 0.65)

                expects = {}
                for name in chars:
                    p = self._portrait_for(name)
                    if p and Path(p).exists():
                        expects[name] = p

                res = vm.check(img_path, expects, warn=warn, fail=fail)
                items, detected = (res if isinstance(res, tuple) else (res, -1))

                # 检不出人脸：不判失败，但要留痕，避免「静默通过」
                if is_face and detected == 0:
                    results.append({
                        "level": "INFO",
                        "shot_id": sid,
                        "notes": ["人脸检不出（侧脸/背影/风格化？），本镜跳过身份校验"],
                    })

                for item in items:
                    # 只有 WARN/FAIL 才上报，OK 不刷屏
                    if item["level"] == "OK":
                        continue
                    results.append({
                        "level": item["level"],
                        "shot_id": sid,
                        "notes": [f'视觉不符：{item["character"]} 和定妆照相似度 {item["sim"]:.3f}'],
                        "character": item["character"],
                        "sim": item["sim"],
                    })
                    if item["level"] == "FAIL":
                        worst = "FAIL"
                    elif worst == "OK":
                        worst = "WARN"
            except Exception as exc:  # noqa: BLE001
                print(f"[视觉记忆] 校验失败（继续）：{exc}")

        # 2. 记录状态
        recorded = False
        if state is not None:
            prev_id = self.state.prev_shot(sid)
            if prev_id:
                conflicts = self.state.check_conflicts(sid, state)
                if conflicts:
                    for c in conflicts:
                        results.append({
                            "level": "WARN",
                            "shot_id": sid,
                            "notes": [f'剧情冲突：{c["character"]} 的 {c["field"]} 从 {c["prev"]!r} 变为 {c["new"]!r}（{c["reason"]}）'],
                        })
                    if worst == "OK":
                        worst = "WARN"

            self.state.record_shot(
                sid,
                characters=state.get("characters", {}),
                scene=state.get("scene", ""),
                light=state.get("light", ""),
                location=state.get("location", ""),
                time_of_day=state.get("time_of_day", ""),
                events=events or state.get("events"),
                image=img_path or "")
            recorded = True

        return {
            "consistency": results,
            "recorded": recorded,
            "level": worst,
        }

    # ---------------- 上一镜画面 ----------------
    def prev_shot_image(self, shot):
        """返回上一镜已经生成的图片路径，用于画面延续。

        这是「时序镜头状态层」的画面关联部分：
            镜 04 生成时，把镜 03 的成品图作为额外参考传给模型，
            让画面构图、光线、人物姿态有连续性，而不是每镜从零开始。

        取图规则：
            1. 按 shot_id 排序，找当前镜的上一镜
            2. 该镜在 story_state 里有 image 记录且文件存在 → 返回
            3. 否则返回 None（不强制，静默跳过）

        为什么不直接扫 images 目录：
            目录里可能有重做的版本，只有 story_state 记录的那张
            才是「这一镜最终采用的那张」，用它才有意义。
        """
        if not self.enabled:
            return None

        sid = shot.get("id") or f'shot_{int(shot.get("index", 0)):03d}'
        prev_id = self.state.prev_shot(sid)
        if not prev_id:
            return None

        prev = self.state.get_shot(prev_id)
        path = prev.get("image")
        if not path:
            return None

        p = Path(path)
        if not p.exists():
            return None
        return p

    # ---------------- 场景内参考（Level 2） ----------------
    def scene_anchor_image(self, shot, script=None):
        """返回同场景的「锚点镜」图片，用于锁住环境。

        和 prev_shot_image 的分工：
            prev_shot_image    → 锁「上一刻的姿态和光」，防跳变
            scene_anchor_image → 锁「这个场景长什么样」，防换景

        为什么需要：
            镜 06 和镜 12 都在「破屋屋内」，中间隔了 5 个镜头。
            只传上一镜的话，环境会在这 5 镜里慢慢漂移（墙变成了石墙、
            窗户从纸窗变成木格窗）。锚点镜把整个场景拽回去。

        锚点选取规则（按优先级）：
            1. 同场景里第一张已生成的图（最能代表这个场景的原貌）
            2. 如果第一镜就是当前镜，取同场景里第二张已生成的
            3. 跨场景不取（不同场景混进参考图会串味）

        Args:
            shot:   当前分镜
            script: 整集剧本（可选）。传了才能按 scene 字段分组；
                    不传则退回「上一次出现的同场景镜」的近似做法。

        Returns:
            Path 或 None
        """
        if not self.enabled:
            return None

        scene = str(shot.get("scene") or "").strip()
        if not scene:
            return None

        sid = shot.get("id") or f'shot_{int(shot.get("index", 0)):03d}'
        cur_idx = int(shot.get("index") or 0)

        # 收集同场景的所有已生成镜（排除当前镜，且只取编号更小的）
        shots_data = self.state.data.get("shots") or {}
        same_scene = []
        for ssid, rec in shots_data.items():
            if ssid == sid:
                continue
            if str(rec.get("scene") or "").strip() != scene:
                continue
            # 只取前面已生成的镜：用后面镜头的图会给当前镜剧透构图
            try:
                other_idx = int(ssid.rsplit("_", 1)[-1])
            except (ValueError, IndexError):
                continue
            if cur_idx and other_idx >= cur_idx:
                continue
            img = rec.get("image")
            if not img or not Path(img).exists():
                continue
            same_scene.append((ssid, img))

        if not same_scene:
            return None

        # 按 shot 编号排序，取最早的那张（场景原貌）
        same_scene.sort(key=lambda x: x[0])
        return Path(same_scene[0][1])

    # ---------------- 整批审核 ----------------
    def audit_episode(self, shots, write_report=True):
        """整集一致性审核（不需要基准，批内找异类）。

        Args:
            shots: [{"id": ..., "path": ...}, ...]

        Returns:
            BatchReport
        """
        # 用一个无基准的检查器做批内审计
        ck = ConsistencyChecker(None)
        report = ck.audit_batch(shots)

        if write_report:
            self.report_path.parent.mkdir(parents=True, exist_ok=True)
            self.report_path.write_text(
                json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8")
        return report

    def summary(self):
        """给 CLI 输出用。"""
        return self.state.summary()
