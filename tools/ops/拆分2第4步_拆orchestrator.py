# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 4 步：orchestrator.py（1,974 行 / 38 个方法）→ orchestrator/ 包。

为什么拆它：
    整条管线的核心，1974 行里 _stage_image 一个方法就 338 行。
    改「出图阶段」和改「成片阶段」要看同一个类，review 时很难定位。

拆分方案（mixin，不改行为）：
    base.py          STAGES / JobResult / 工具函数 / 基础设施方法 + run()
    stages_script.py 剧本 + 角色参考图 + 故事状态推断
    stages_image.py  出图 + 一致性审计 + 聚类审计
    stages_media.py  视频 / 配音 / BGM
    stages_edit.py   成片 + 汇报
    extras.py        3D / 电台
    __init__.py      组装 Orchestrator 并转发老名字

为什么 mixin 而不是拆自由函数：
    38 个方法共享 25+ 个实例属性（job/state/cfg/progress…）。
    拆自由函数要把这些都变参数，改动面更大；mixin 只是把方法挪文件，
    `self.xxx` 一个字不改。
"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_split2")
OLD = R / "src/manju/core/orchestrator.py"
PKG = R / "src/manju/core/orchestrator"

BASE_METHODS = ["__init__", "bind_job", "_prog", "_prog_stage", "_prog_item",
                "_prog_done", "_spend", "p", "_log_event", "_record", "_todo",
                "run", "_prepare", "_safe_name", "_pick_ext", "_is_newer_than",
                "_load_script", "_find_manual", "_find_manual_audio",
                "_flush_todos", "_write_todo_xlsx", "_existing_pack"]

GROUPS = {
    "stages_script": ["_stage_script", "_promote_manual_ref", "_char_ref_path",
                      "_ensure_char_refs", "_infer_story_state", "_extract_clothing"],
    "stages_image": ["_stage_image", "_run_consistency_audit", "_run_cluster_audit"],
    "stages_media": ["_stage_video", "_stage_audio", "_stage_bgm"],
    "stages_edit": ["_stage_edit", "_stage_report"],
    "extras": ["render_3d", "render_radio"],
}

TITLES = {
    "base": ("管线的底座：STAGES / JobResult / 工具函数 / 基础设施方法 / 主流程 run()。\n\n"
             "「所有阶段都要用」的东西放这里：进度上报、记账、日志、待办，\n"
             "以及把各阶段串起来的 run()。要看阶段顺序就找 run()。"),
    "stages_script": ("剧本阶段：写/改剧本、角色参考图、故事状态推断。\n\n"
                      "状态推断放这里是因为它读的是剧本里的人和剧情，\n"
                      "输出给后面的出图/出视频用（伤痕、服装要跨镜保持）。"),
    "stages_image": ("出图阶段（含一致性审计）。\n\n"
                     "_stage_image 是全管线最长的单个方法：分镜、参考图、重试、\n"
                     "切头检测、失败降级都在里面。审计方法读的是出图结果，所以同文件。"),
    "stages_media": ("视频 / 配音 / BGM 三个阶段。\n\n"
                     "三者共同点：都调外部生成服务 + 都要落盘校验，失败模式相似\n"
                     "（超时、内容不合规、额度不足），所以放在一起。"),
    "stages_edit": ("成片阶段与汇报：合成、字幕、调色、导出清单、最终统计。\n\n"
                    "这是花钱最多的一段（视频合成 + 调色），失败处理最多。"),
    "extras": ("扩展渲染：3D 与电台。\n\n"
               "不属于主管线，依赖外部程序（blender / ffmpeg）；\n"
               "不可用时返回明确错误，不能崩掉整条流水线。"),
}

IMPORT_BLOCK = """import json
import shutil
import time
from pathlib import Path

from .. import atomic, integrity, lock, state
from .. import video_prompt
from ..cost import Cost, CostLedger, fmt_yuan
from ... import config, memory as mem_mod, shots as shots_mod
from ... import tts as tts_mod
from ...plugins import base as pbase, registry
"""


def mixin_name(mod):
    return "".join(w.title() for w in mod.split("_")) + "Mixin"


def main():
    src = OLD.read_text(encoding="utf-8")
    tree = ast.parse(src)
    lines = src.split("\n")

    consts, funcs = {}, {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    consts[t.id] = "\n".join(lines[n.lineno - 1:n.end_lineno])
        elif isinstance(n, ast.FunctionDef):
            funcs[n.name] = "\n".join(lines[n.lineno - 1:n.end_lineno])

    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    job_result = next(c for c in classes if c.name == "JobResult")
    orch = next(c for c in classes if c.name == "Orchestrator")

    methods = {}
    for n in orch.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = n.lineno - 1
            while start > orch.lineno and lines[start - 1].lstrip().startswith("#"):
                start -= 1
            methods[n.name] = "\n".join(lines[start:n.end_lineno])

    assigned = set(BASE_METHODS) | {m for ms in GROUPS.values() for m in ms}
    missing = set(methods) - assigned
    if missing:
        raise SystemExit("有方法没分配: %s" % sorted(missing))
    unknown = assigned - set(methods)
    if unknown:
        raise SystemExit("分配表里有不存在的方法: %s" % sorted(unknown))

    PKG.mkdir(parents=True, exist_ok=True)

    def write_module(name, doc, body):
        p = PKG / ("%s.py" % name)
        p.write_text('# -*- coding: utf-8 -*-\n"""%s"""\n\n%s\n\n\n%s\n'
                     % (doc, IMPORT_BLOCK, body), encoding="utf-8")
        print("  ✅ %-18s %4d 行" % (p.name, len(p.read_text(encoding="utf-8").split("\n"))))

    # ---------- base.py ----------
    base_parts = []
    if consts:
        base_parts.append("\n\n".join(consts[k] for k in consts))
    if funcs:
        base_parts.append("\n\n".join(funcs[k] for k in funcs))
    base_parts.append("\n".join(lines[job_result.lineno - 1:job_result.end_lineno]))
    base_parts.append("class OrchestratorBase:\n"
                      + "\n\n".join(methods[m] for m in BASE_METHODS))
    write_module("base", TITLES["base"], "\n\n\n".join(base_parts))

    # ---------- 各 mixin ----------
    for name, ms in GROUPS.items():
        body = "class %s:\n%s" % (mixin_name(name), "\n\n".join(methods[m] for m in ms))
        write_module(name, TITLES[name], body)

    # ---------- __init__.py ----------
    init = ['# -*- coding: utf-8 -*-',
            '"""管线编排（对外 API 与拆分前一致：Orchestrator / JobResult / STAGES 等）。',
            '',
            '内部按阶段拆成 6 个 mixin 文件；实例属性共享，',
            '所以拆开只是方法换了文件，运行行为完全不变。',
            '"""',
            'from .base import (STAGES, JobResult, OrchestratorBase,  # noqa: F401',
            '                   _normalize, _suggest, _video_prompt_for)']
    for n in GROUPS:
        init.append("from .%s import %s" % (n, mixin_name(n)))
    init += ["", "",
             "class Orchestrator(OrchestratorBase, %s):" % ", ".join(mixin_name(n) for n in GROUPS),
             '    """按 STAGES 顺序跑各阶段；各阶段实现分布在 mixin 里。"""',
             "",
             "",
             '__all__ = ["Orchestrator", "JobResult", "STAGES"]']
    (PKG / "__init__.py").write_text("\n".join(init) + "\n", encoding="utf-8")
    print("  ✅ %-18s %4d 行" % ("__init__.py",
                                 len((PKG / "__init__.py").read_text(encoding="utf-8").split("\n"))))

    OLD.unlink()
    print("  ✅ 删除旧的 orchestrator.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
