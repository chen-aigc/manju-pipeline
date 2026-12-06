# -*- coding: utf-8 -*-
"""管线的底座：STAGES / JobResult / 工具函数 / 基础设施方法 / 主流程 run()。

「所有阶段都要用」的东西放这里：进度上报、记账、日志、待办，
以及把各阶段串起来的 run()。要看阶段顺序就找 run()。"""

import json
import time
from pathlib import Path
from .. import atomic, lock, state
from .. import video_prompt
from ..cost import CostLedger
from ... import config, memory as mem_mod
from ...plugins import registry


STAGES = ("script", "image", "video", "audio", "bgm", "edit", "report")


def _video_prompt_for(shot):
    """给视频模型拼提示词。

    为什么要单独一个函数而不是内联：
        1. 要能一键退回旧行为（VIDEO_PROMPT=off），改坏了不用改代码；
        2. 中文翻译函数 zh_to_en 在 ../image_gen.py，延迟 import 避免
           模块级循环依赖（image_gen 也会 import core 里的东西）。

    VIDEO_PROMPT=off 时退回改造前的行为（只传 image_prompt_en），
    用于对比实验或出问题时应急。
    """
    if str(getattr(config, "VIDEO_PROMPT", "motion")).lower() in ("off", "0",
                                                                  "false",
                                                                  "legacy"):
        return str((shot or {}).get("image_prompt_en") or "")

    translate = None
    try:
        from ...image_gen import zh_to_en
        translate = zh_to_en
    except Exception:  # noqa: BLE001
        translate = None

    text = video_prompt.build_video_prompt(shot, translate=translate)
    if not text:
        # 这一镜既没动作也没环境动态 → 退回静态描述，总比空提示词强
        return str((shot or {}).get("image_prompt_en") or "")
    return text

def _normalize(text):
    """去掉格式差异与浮点噪声，用于判断 JSON 内容是否真的变了。"""
    try:
        data = json.loads(text or "{}")
    except Exception:  # noqa: BLE001
        return str(text or "")

    def _round(obj):
        if isinstance(obj, dict):
            return {k: _round(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_round(v) for v in obj]
        if isinstance(obj, float):
            return round(obj, 3)      # 时长类浮点只到毫秒，足够
        return obj

    return json.dumps(_round(data), ensure_ascii=False, sort_keys=True)

def _suggest(item):
    kind = item.get("kind")
    if kind == "image":
        return f'把新图改名为 shot_{item.get("shot") or 0:02d}.png 放进 manual/images/'
    if kind == "video":
        return f'把视频命名为 shot_{item.get("shot") or 0:02d}.mp4 放进 manual/videos_ok/'
    if kind == "audio":
        return "把录音放进 manual/audio/"
    if kind == "memory_corrupt":
        return "检查 memory.json，或从 .bak 恢复"
    if kind == "file_corrupt":
        return "检查 _corrupt/ 里的文件"
    return ""


class JobResult:
    def __init__(self):
        self.ok = False
        self.video = None
        self.pack = None
        self.report = None
        self.state = {}
        self.ledger = None
        self.todos = []
        self.errors = []
        self.needs_manual = False

    def summary(self):
        st = self.state.get("items", {})
        counts = {}
        for v in st.values():
            k = v.get("status", "unknown")
            counts[k] = counts.get(k, 0) + 1
        return {
            "ok": self.ok,
            "video": str(self.video) if self.video else None,
            "pack": str(self.pack) if self.pack else None,
            "report": str(self.report) if self.report else None,
            "counts": counts,
            "todos": len(self.todos),
            "cost": self.ledger.summary() if self.ledger else {},
            "errors": self.errors,
        }


class OrchestratorBase:
    def __init__(self, project_name, chapter, source_text="", target_shots=40,
                 providers=None, project_dir=None, resume=True,
                 cancel_event=None, on_stage=None):
        self.name = project_name
        self.chapter = int(chapter)
        self.source_text = source_text
        self.target_shots = int(target_shots or 40)
        self.resume = resume
        self.cancel_event = cancel_event      # threading.Event，可选
        self.on_stage = on_stage              # fn(stage, done, total)

        self.dir = Path(project_dir or (Path(config.PROJECTS_DIR) / project_name))
        self.dir.mkdir(parents=True, exist_ok=True)
        self.chapter_dir = self.dir / (f"chapter_{self.chapter:03d}")
        for sub in ("images", "audio", "videos", "manual", "manual_todo"):
            (self.chapter_dir / sub).mkdir(parents=True, exist_ok=True)

        self.memory = mem_mod.Memory(self.dir / "memory.json")
        self.state = state.StateStore(self.chapter_dir / "state.json")
        self.ledger = CostLedger()
        self.result = JobResult()
        self.result.ledger = self.ledger

        # 剧情连贯钩子（状态继承 + 一致性检查）
        # 可用 STORY_HOOKS=0 关闭
        self.story_hooks = None
        if getattr(config, "STORY_HOOKS_ENABLED", True):
            try:
                from ..story_hooks import StoryHooks
                chars_dir = Path(config.ASSETS_DIR) / "characters"
                self.story_hooks = StoryHooks(self.chapter_dir, chars_dir)
            except Exception as exc:  # noqa: BLE001
                print(f"[编排] 剧情钩子初始化失败（不影响主流程）：{exc}")

        # 拷贝一份再用。p() 会把「插件名字」换成「插件实例」缓存在这里，
        # 如果直接用调用方的 dict，就会把 job.providers 也改掉 ——
        # 那份 dict 是要序列化存盘的，塞进对象之后 _jobs.json 就写不进去了
        # （实测报 "Object of type MockScript is not JSON serializable"）。
        self._providers = dict(providers) if providers else {}
        self._log = None
        self._todos = []

        # 进度追踪用：任务 id（由 JobManager 注入，手动跑时为 None）
        self.job_id = ""
        self._progress = None

    # ---------------- 进度追踪 ----------------
    def bind_job(self, job_id):
        """绑定任务 id 到全局进度追踪器。"""
        self.job_id = str(job_id or "")
        if self.job_id:
            try:
                from ..progress import tracker
                self._progress = tracker
            except Exception:  # noqa: BLE001
                self._progress = None
        return self

    def _prog(self):
        """取进度追踪器（未绑定时返回 None）。"""
        if self._progress is None or not self.job_id:
            return None
        return self._progress

    def _prog_stage(self, stage, total=0):
        """登记一个阶段（同时把所有细项写进 state，供前端展示）。"""
        p = self._prog()
        if p is None:
            return
        p.start_stage(self.job_id, stage, total=total, label=stage)
        p.log(self.job_id, f"阶段 {stage} 开始（共 {total} 项）")

    def _prog_item(self, stage, item_key, label=""):
        p = self._prog()
        if p is None:
            return
        p.start_item(self.job_id, stage, item_key, label=label)

    def _prog_done(self, stage, item_key, ok=True, cost=0.0,
                   elapsed=None, error="", detail=None):
        p = self._prog()
        if p is None:
            return
        p.finish_item(self.job_id, stage, item_key, ok=ok, cost=cost,
                      elapsed=elapsed, error=error, detail=detail)

    # ---------------- 成本记账 ----------------
    def _spend(self, stage, shot_idx=None, amount=0.0):
        """检查这一笔花完之后有没有超预算（不负责记账）。

        为什么不再在这里记账：
            记账已经在 _record() 里做了 —— 它调 usage_db.record(...)
            把 stage / job_id / shot / cost_micro 一并写进明细库。
            这里原来还会再写一遍 spend.json，等于同一个系统两本账，
            展示层还因此出现过两个对不上的「累计花费」（¥26.85 vs ¥14.12）。
            现在 usage.db 是唯一数据源，这个方法只做告警判断。
        """
        if not amount or float(amount) <= 0:
            return
        try:
            from ..spend import spend
        except Exception as exc:  # noqa: BLE001
            print(f"[成本] 导入 spend 失败：{exc!r}")
            return

        try:
            from ..alerting import alerts, cost_alert

            job_id = self.job_id or "manual"
            shot_id = f"shot_{int(shot_idx):03d}" if shot_idx is not None else None

            # 告警（走统一告警系统，带去重）
            spend.load_budget_from_config()
            alerts.load_from_config()
            b = spend.budget

            # 单镜超阈值
            if shot_id and b.get("per_shot", 0) > 0:
                s = spend.shot_summary(job_id, shot_id)
                if s["total"] > b["per_shot"]:
                    cost_alert(job_id, shot_id, s["total"], b["per_shot"])

            # 单任务超阈值
            if b.get("per_job", 0) > 0:
                j = spend.job_summary(job_id)
                if j["total"] > b["per_job"]:
                    alerts.emit(
                        "cost", f"{job_id}/total", "error",
                        f'任务 {job_id} 累计 ¥{j["total"]:.3f} 超过阈值 ¥{b["per_job"]:.2f}',
                        value=round(j["total"], 4), limit=b["per_job"],
                        job_id=job_id)

            # 日累计超阈值
            if b.get("daily", 0) > 0:
                today = spend.daily_summary(days=1).get("today", 0)
                if today > b["daily"]:
                    alerts.emit(
                        "cost", "daily", "error",
                        f'今日累计 ¥{today:.2f} 超过阈值 ¥{b["daily"]:.2f}',
                        value=round(today, 4), limit=b["daily"])
        except Exception as exc:  # noqa: BLE001
            print(f"[成本] 记账失败：{exc!r}")

    # ---------------- 插件获取 ----------------
    def p(self, kind, **bind):
        """取插件实例。

        self._providers 里可能存的是插件名（Web 传 {"image": "doubao"}），
        也可能是插件实例。这里统一转成实例并缓存。
        """
        if kind in self._providers:
            obj = self._providers[kind]
            if not isinstance(obj, str):
                return obj

            # 是名字：实例化并缓存
            cls = registry.get_class(kind, obj)
            if cls is None:
                raise RuntimeError(
                    "%s/%s 插件不存在（可用：%s）"
                    % (kind, obj, ", ".join(
                        registry.registry_snapshot().get(kind) or [])))
            inst = cls(**bind) if bind else cls()
            self._providers[kind] = inst
            return inst

        return registry.pick(kind)

    def _log_event(self, **ev):
        ev.setdefault("chapter", self.chapter)
        ev.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%S"))

        # 无论用哪种日志插件，都写一份 jsonl 事件流，供 Web 日志页读取
        try:
            logs = self.chapter_dir / "logs"
            logs.mkdir(parents=True, exist_ok=True)
            line = json.dumps(ev, ensure_ascii=False)
            with open(logs / "events.jsonl", "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception:  # noqa: BLE001
            pass

        try:
            lg = registry.pick("log")
        except Exception:  # noqa: BLE001
            return
        try:
            lg.log(ev)
        except Exception:  # noqa: BLE001
            pass
        if self._log is None:
            self._log = lg

    def _record(self, stage, provider, cost, shot=None, status="ok",
                msg="", elapsed=0.0,
                tokens_in=0, tokens_out=0, tokens_total=0,
                images=0, seconds=0.0, chars=0, model="",
                usage=None):
        """记一次调用。

        ledger / state / 事件日志 / 用量数据库 四处同时记。
        usage 是插件返回的原始用量字典（可选），会解出 token 等细项。
        """
        self.ledger.add(stage, provider, cost, shot=shot,
                        action="generate", status=status)
        si = cost.amount_si
        if si:
            self.state.add_cost(si)
        self._log_event(stage=stage, provider=provider, shot=shot,
                        status=status, elapsed=round(elapsed, 2),
                        cost_si=si, detail=msg,
                        cost_source=cost.source.value)

        # 用量数据库
        try:
            from .. import usage_db

            si2 = int(cost.amount_si or 0)
            usage_db.record(
                stage=stage, provider=provider, model=model,
                project=self.name, chapter=self.chapter, shot=shot,
                job_id=getattr(self, "job_id", "") or "",
                tokens_in=int(tokens_in or 0),
                tokens_out=int(tokens_out or 0),
                tokens_total=int(tokens_total or 0),
                images=int(images or 0),
                seconds=float(seconds or 0),
                chars=int(chars or 0),
                cost_micro=si2 * 100,   # 1 元 = 10000 丝 = 1000000 微元，所以 1 丝 = 100 微元
                cost_source=cost.source.value,
                status=status, elapsed=elapsed, error=msg)
        except Exception:  # noqa: BLE001
            pass

    def _todo(self, kind, shot, reason, extra=None):
        item = {"kind": kind, "shot": shot, "reason": reason,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if extra:
            item.update(extra)
        self._todos.append(item)

    # ---------------- 主流程 ----------------
    def run(self, stages=None):
        from ..circuit import CircuitOpen

        stages = stages or STAGES
        t_all = time.time()

        lk = lock.ProjectLock(self.dir, timeout_min=config.LOCK_TIMEOUT_MIN
                              if hasattr(config, "LOCK_TIMEOUT_MIN") else 3,
                              wait_max_min=0)
        lk._started_ts = t_all
        try:
            lk.acquire()
        except lock.LockBusy:
            raise

        try:
            self._prepare()

            # 从非 script 阶段开始跑时，先把已有剧本读进来
            script = None
            if stages and stages[0] != "script":
                script = self._load_script()

            for i, st in enumerate(stages):
                # 每个阶段之间检查取消
                if self.cancel_event is not None and self.cancel_event.is_set():
                    print("[编排] 收到取消信号，当前阶段结束后停止")
                    self.state.data["stage"] = "cancelled"
                    self.state.save()
                    self.result.errors.append("用户取消")
                    break

                if self.on_stage is not None:
                    try:
                        self.on_stage(st, i, len(stages))
                    except Exception:  # noqa: BLE001
                        pass

                fn = getattr(self, "_stage_" + st, None)
                if fn is None:
                    continue
                self.state.data["stage"] = st
                self.state.save()
                t0 = time.time()
                try:
                    # 两个分支其实一样（都是 fn(script)），是重构留下的多余三元
                    out = fn(script)
                    if st == "script":
                        script = out
                except CircuitOpen as exc:
                    # 熔断：不吞掉。吞掉会继续跑后面的阶段，等于白烧钱。
                    self.result.errors.append(str(exc))
                    self.state.data["stage"] = "circuit_open"
                    self.state.data["circuit_open"] = exc.reason
                    self.state.save()
                    print(f"[编排] ⚠️ {exc}")
                    raise
                except Exception as exc:  # noqa: BLE001
                    self.result.errors.append(f"{st}: {exc}")
                    print(f"[编排] {st} 阶段失败：{exc}")
                    if config.STRICT_MODE if hasattr(config, "STRICT_MODE") else False:
                        raise

                lk.heartbeat()
                print(f"[编排] {st:<6} 完成 {time.time() - t0:.1f}s")

                if self.on_stage is not None:
                    try:
                        self.on_stage(st, i + 1, len(stages))
                    except Exception:  # noqa: BLE001
                        pass

            cancelled = (self.cancel_event is not None
                         and self.cancel_event.is_set())
            self.state.data["stage"] = "cancelled" if cancelled else "done"
            self.state.save()
            self.result.ok = bool(self.result.video and Path(self.result.video).exists())

        finally:
            lk.release()
            self._flush_todos()

        self.result.state = self.state.data
        self.result.todos = self._todos
        print("\n" + self.ledger.text())
        print(f"总耗时 {(time.time() - t_all) / 60:.1f} 分钟")
        return self.result

    def _prepare(self):
        """启动清理：残留 .tmp、坏文件隔离、超时锁。"""
        rep = state.prepare_workdir(self.chapter_dir)
        if rep["tmp_removed"]:
            print(f'[编排] 清理残留临时文件 {rep["tmp_removed"]} 个')
        for path, reason, dest in rep["quarantined"]:
            print(f"[编排] 隔离坏文件 {Path(path).name}（{reason}）")
            self._todo("file_corrupt", Path(path).stem, reason,
                       {"file": str(path), "moved_to": str(dest) if dest else ""})

        # 记忆损坏提示
        if getattr(self.memory, "corrupt", False):
            self._todo("memory_corrupt", None,
                       "memory.json 损坏，已降级为空记忆")

    @staticmethod
    def _safe_name(name):
        bad = set('\\/:*?"<>|')
        return "".join(c if c not in bad else "_" for c in str(name))[:40]

    def _pick_ext(self, kind):
        """取扩展类插件（3d / radio），优先用已指定的，其次自动选。"""
        if kind in self._providers:
            from ...plugins import registry
            cls = registry.get_class(kind, self._providers[kind])
            if cls is None:
                raise RuntimeError(f"{kind}/{self._providers[kind]} 不存在")
            return cls()
        from ...plugins import registry
        registry.load_all()
        return registry.pick(kind)

    def _is_newer_than(self, target, sources):
        """target 是否比所有存在的 sources 都新。"""
        target = Path(target)
        if not target.exists():
            return False
        t = target.stat().st_mtime
        for s in sources:
            if s and Path(s).exists() and Path(s).stat().st_mtime > t:
                return False
        return True

    # ---------------- 辅助 ----------------
    def _load_script(self):
        """从磁盘读已有剧本（供非 script 阶段使用）。"""
        p = self.chapter_dir / "script.json"
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if data.get("shots"):
                return data
        except Exception:  # noqa: BLE001
            pass
        return None

    def _find_manual(self, sub, idx, exts):
        d = self.chapter_dir / "manual" / sub
        if not d.exists():
            return None
        for ext in exts:
            for cand in (d / (f"shot_{idx:02d}{ext}"),
                         d / (f"{idx:02d}{ext}")):
                if cand.exists():
                    return cand
        return None

    def _find_manual_audio(self, shot_idx, line_no):
        """找人工配音文件。

        支持这些命名：
            manual/audio/s01_01.mp3
            manual/audio/s01_01_台词.mp3
            manual/audio/shot_01_01.mp3
        """
        d = self.chapter_dir / "manual" / "audio"
        if not d.exists():
            return None

        stems = [
            f"s{shot_idx:02d}_{line_no:02d}",
            f"shot_{shot_idx:02d}_{line_no:02d}",
        ]
        exts = (".mp3", ".wav", ".m4a", ".aac")

        # 先精确匹配
        for stem in stems:
            for ext in exts:
                p = d / (stem + ext)
                if p.exists() and p.stat().st_size > 512:
                    return p

        # 再模糊匹配（文件名以 stem 开头，后面可能带台词）
        for p in sorted(d.iterdir()):
            if not p.is_file() or p.suffix.lower() not in exts:
                continue
            for stem in stems:
                if p.stem.startswith(stem) and p.stat().st_size > 512:
                    return p

        return None

    def _flush_todos(self):
        """把失败清单写进 manual_todo/。"""
        if not self._todos:
            return
        d = self.chapter_dir / "manual_todo"
        d.mkdir(parents=True, exist_ok=True)

        atomic.atomic_write_text(
            d / "todos.json",
            json.dumps(self._todos, ensure_ascii=False, indent=2))

        # 按类型分表
        for kind in ("image", "video", "audio", "memory_corrupt", "file_corrupt"):
            items = [x for x in self._todos if x["kind"] == kind]
            if not items:
                continue
            try:
                self._write_todo_xlsx(d / (f"{kind}.xlsx"), items)
            except Exception:  # noqa: BLE001
                pass

        print(f"[编排] 待人工处理 {len(self._todos)} 项 → {d}")

    @staticmethod
    def _write_todo_xlsx(path, items):
        import openpyxl
        from openpyxl.styles import Font
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "待处理"
        headers = ["镜头", "原因", "建议操作", "创建时间"]
        ws.append(headers)
        for c in range(1, len(headers) + 1):
            ws.cell(row=1, column=c).font = Font(bold=True)
        for it in items:
            ws.append([it.get("shot") or "-", it.get("reason", ""),
                       _suggest(it), it.get("created_at", "")])
        ws.freeze_panes = "A2"
        for col in ws.columns:
            letter = col[0].column_letter
            width = max(10, min(50, max(
                sum(2 if ord(ch) > 127 else 1 for ch in str(c.value or ""))
                for c in col) + 2))
            ws.column_dimensions[letter].width = width
        wb.save(str(path))

    def _existing_pack(self):
        p = self.chapter_dir / "pack"
        return p if p.exists() else None
