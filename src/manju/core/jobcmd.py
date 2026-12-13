# -*- coding: utf-8 -*-
"""任务执行入口：把「跑一集」封装成可被外部调度的独立进程。

为什么需要它：
    以前 JobManager 在本进程里用线程跑 Orchestrator，进度靠回调改内存对象。
    现在并发（worker 数、超时、取消、重启恢复）交给 Go 服务，Go 只能调外部命令，
    所以需要一个「拿 JSON 描述进去、跑完把结果写文件」的入口。

约定（和 Go 服务之间的契约）：
    输入   payload.json  {project, chapters, target_shots, stages, providers,
                         projects_dir, progress_file, result_file, dry_run}
    进度   progress.jsonl 每行 {"stage": "...", "done": N, "total": M}
    结果   result.json   {status: done|failed|pending|cancelled, ok, error,
                         needs_manual, results: [...]}
    退出码  0 = 正常跑完（状态看 result.json）；非 0 = 进程崩了

用法：
    python -m manju.core.jobcmd --payload D:\\work\\job.json
"""
import argparse
import json
import os
import sys
import time
import traceback


def _write_progress(progress_file, stage, done, total):
    """追加一行进度；必须 flush —— Go 侧是边跑边读的。"""
    if not progress_file:
        return
    try:
        with open(progress_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"stage": stage, "done": done, "total": total},
                               ensure_ascii=False) + "\n")
            f.flush()
    except Exception:  # noqa: BLE001
        pass


def _simulate(payload, progress_file):
    """dry_run：不调模型，只按阶段推进进度，用来验证调度链路。"""
    stages = payload.get("stages") or ["script", "image", "video", "audio", "bgm", "edit", "report"]
    chapters = payload.get("chapters") or [1]
    total = len(chapters) * len(stages)
    done = 0
    for ch in chapters:
        for st in stages:
            done += 1
            _write_progress(progress_file, st, done, total)
            time.sleep(float(payload.get("dry_run_delay") or 0.05))
    return {
        "status": "done", "ok": True, "error": "", "needs_manual": False,
        "results": [{"chapter": ch, "ok": True, "video": None, "report": None,
                     "cost": {"total_min_yuan": 0}, "counts": {}, "todos": 0,
                     "errors": []} for ch in chapters],
    }


def _run_real(payload, progress_file):
    """真正跑：按 JobManager 的语义逐集执行，结果结构与它保持一致。"""
    from ..core.orchestrator import Orchestrator
    from ..core.circuit import CircuitOpen
    from ..core.progress import tracker as _pt

    project = payload["project"]
    chapters = payload.get("chapters") or [1]
    projects_dir = payload.get("projects_dir")
    stages = payload.get("stages")
    project_dir = os.path.join(projects_dir, project) if projects_dir else None

    n_ch = len(chapters)
    n_st = len(stages or ("script", "image", "video", "audio", "bgm", "edit", "report"))
    results = []
    all_ok, needs_manual, error = True, False, ""

    for idx, ch in enumerate(chapters):
        def on_stage(stage, done, total, _idx=idx):
            """编排器回调：把「第几镜、处于哪个阶段」换算成全局进度写盘。"""
            _write_progress(progress_file, stage, _idx * n_st + done, n_ch * n_st)

        orc = Orchestrator(
            project, ch,
            source_text=payload.get("source_text") or "",
            target_shots=int(payload.get("target_shots") or 40),
            providers=payload.get("providers") or None,
            project_dir=project_dir,
            on_stage=on_stage,
        )
        try:
            _pt.start_job(payload.get("job_id") or "jobcmd", total_items=n_ch * n_st)
        except Exception:  # noqa: BLE001
            pass
        try:
            res = orc.run(stages=stages)
        except CircuitOpen as exc:
            error = str(exc)[:500]
            all_ok = False
            break  # 熔断：账号欠费/服务挂了，继续跑只会继续失败
        except Exception as exc:  # noqa: BLE001
            error = "第%s集：%s" % (ch, exc)
            print("[jobcmd] 第%s集失败：%s" % (ch, traceback.format_exc()[-600:]),
                  file=sys.stderr)
            all_ok = False
            continue

        one = {
            "chapter": ch,
            "ok": bool(res.ok),
            "video": str(res.video) if res.video else None,
            "report": str(res.report) if res.report else None,
            "cost": (res.ledger.summary() if res.ledger else {}),
            "counts": res.summary().get("counts", {}),
            "todos": len(res.todos),
            "errors": res.errors[:3],
        }
        results.append(one)
        if not res.ok:
            all_ok = False
            if getattr(res, "needs_manual", False):
                needs_manual = True

    if all_ok:
        status = "done"
    elif needs_manual and all((r.get("ok") or not r.get("errors")) for r in results):
        status = "pending"
    else:
        status = "failed"
    return {"status": status, "ok": status == "done", "error": error,
            "needs_manual": needs_manual, "results": results}


def main(argv=None):
    """读 payload → 执行（真跑或 dry_run）→ 原子写 result.json；返回进程退出码。"""
    ap = argparse.ArgumentParser(description="单任务执行入口（供 Go 服务调度）")
    ap.add_argument("--payload", required=True, help="payload.json 路径")
    args = ap.parse_args(argv)

    with open(args.payload, "r", encoding="utf-8") as f:
        payload = json.load(f)
    progress_file = payload.get("progress_file")
    result_file = payload.get("result_file")

    try:
        if payload.get("dry_run"):
            result = _simulate(payload, progress_file)
        else:
            result = _run_real(payload, progress_file)
    except Exception as exc:  # noqa: BLE001
        result = {"status": "failed", "ok": False, "needs_manual": False,
                  "error": str(exc)[:500], "results": []}
        print("[jobcmd] 崩溃：%s" % traceback.format_exc()[-800:], file=sys.stderr)

    if not result_file:
        print("[jobcmd] payload 缺少 result_file，无法回报结果", file=sys.stderr)
        return 1
    if result_file:
        try:
            os.makedirs(os.path.dirname(result_file) or ".", exist_ok=True)
            tmp = result_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, result_file)
        except Exception as exc:  # noqa: BLE001
            print("[jobcmd] 写结果失败：%r" % (exc,), file=sys.stderr)
            return 2

    print("[jobcmd] 完成：status=%s results=%d" % (result["status"], len(result["results"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
