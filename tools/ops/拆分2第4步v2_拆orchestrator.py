# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 4 步（v2）：orchestrator.py → orchestrator/ 包，用 mixin 分阶段。

v1 为什么失败（记下来，别再犯）：
    我用正则「把相对导入加一层」时，只保留了 `import` 后面的第一个名字，
    把 `from .. import atomic, integrity, lock, state` 改成了
    `from .. import atomic` —— 其余三个名字全丢了，
    `from .. import image_gen as _ig` 也丢了别名，于是运行时一堆 NameError。

v2 的做法（简单且不会丢东西）：
    每个新文件都**原封不动复制原文件顶部的 import 块**，
    只把相对导入的「点数」整体 +1（因为包深了一层），
    其余一个字符都不动；函数体内的懒导入同样只改点数。
    多出来的未使用导入交给 `ruff --fix` 清理。
"""
import ast
import re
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


def mixin_name(mod):
    return "".join(w.title() for w in mod.split("_")) + "Mixin"


def up_level(code: str) -> str:
    """把所有相对导入的点数 +1（保持名字、别名、逗号列表原样）。"""
    def repl(m):
        return "%sfrom %s%s import %s" % (m.group(1), m.group(2) + ".",
                                          m.group(3), m.group(4))
    return re.sub(r"^(\s*)from (\.+)([\w.]*) import (.+)$", repl, code, flags=re.M)


def main():
    src = OLD.read_text(encoding="utf-8")
    tree = ast.parse(src)
    lines = src.split("\n")

    # 原文件的 import 块（连续段）
    import_lines = []
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            import_lines.append("\n".join(lines[n.lineno - 1:n.end_lineno]))
    header = up_level("\n".join(import_lines))
    print("  原始 import 块 → 包内版本:")
    for l in header.split("\n"):
        print("     %s" % l)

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
            methods[n.name] = up_level("\n".join(lines[start:n.end_lineno]))

    assigned = set(BASE_METHODS) | {m for ms in GROUPS.values() for m in ms}
    missing = set(methods) - assigned
    unknown = assigned - set(methods)
    if missing or unknown:
        raise SystemExit("方法分配不一致: 未分配=%s 不存在=%s"
                         % (sorted(missing), sorted(unknown)))

    PKG.mkdir(parents=True, exist_ok=True)

    def write(name, doc, body):
        p = PKG / ("%s.py" % name)
        p.write_text('# -*- coding: utf-8 -*-\n"""%s"""\n\n%s\n\n\n%s\n'
                     % (doc, header, body), encoding="utf-8")
        print("  ✅ %-18s %4d 行" % (p.name, len(p.read_text(encoding="utf-8").split("\n"))))

    # base.py
    parts = [up_level("\n\n".join(consts.values()))]
    parts.append(up_level("\n\n".join(funcs[k] for k in funcs)))
    parts.append("\n".join(lines[job_result.lineno - 1:job_result.end_lineno]))
    parts.append("class OrchestratorBase:\n"
                 + "\n\n".join(methods[m] for m in BASE_METHODS))
    write("base", TITLES["base"], "\n\n\n".join(parts))

    for name, ms in GROUPS.items():
        body = "class %s:\n%s" % (mixin_name(name), "\n\n".join(methods[m] for m in ms))
        write(name, TITLES[name], body)

    # __init__.py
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
             '    """按 STAGES 顺序跑各阶段；阶段实现分布在 mixin 里。"""',
             "",
             "",
             '__all__ = ["Orchestrator", "JobResult", "STAGES"]']
    (PKG / "__init__.py").write_text("\n".join(init) + "\n", encoding="utf-8")
    print("  ✅ %-18s %4d 行" % ("__init__.py",
                                 len((PKG / "__init__.py").read_text(encoding="utf-8").split("\n"))))

    OLD.unlink()
    print("  ✅ 删除旧 orchestrator.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
