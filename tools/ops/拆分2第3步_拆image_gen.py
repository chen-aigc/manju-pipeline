# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 3 步：image_gen.py（1,822 行）→ image_gen/ 包（6 个模块）。

为什么拆它：
    这个文件同时装着四类完全不同的东西：
        1. ComfyUI 的 HTTP 客户端（连服务、排队、等待、下载）
        2. 提示词素材表（几百行常量：风格前缀、光线、材质、中文映射…）
        3. 提示词拼装（把素材表拼成一段能用的提示词，476 行那个大函数）
        4. 出图编排（generate_one / upscale_hires）
    改「加点风格」和改「ComfyUI 接口」是两件事，却要读同一个文件。

拆分方案（严格按依赖方向，无循环）：
    prompts_data.py   纯常量表（无依赖）
    prompts_parts.py  文本处理小件（中文→英文、清理、场景/光线片段）
    prompts_build.py  拼装入口（build_prompts / build_prompts_sdxl / build_prompts_model）
    comfy.py          ComfyUI 客户端（连接 / 工作流改写 / 上传 / 排队 / 下载）
    checks.py         出图后检查（切头检测、图片有效性）
    generate.py       编排（generate_one / upscale_hires）
    __init__.py       **对外 API 完全不变的转发层**（老代码 import 不受影响）

做法：
    用 ast 取每个顶层单元的原始源码，按依赖图分层放置；
    每个模块只 import 自己用到的兄弟名字（自动算，不手抄）；
    __init__ 显式 re-export 全部名字（含下划线开头的内部函数，
    因为测试/外部脚本有直接引用）。
"""
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju_split2")
OLD = R / "src/manju/image_gen.py"
PKG = R / "src/manju/image_gen"

# 单元 → 目标模块（按依赖分层；同名常量统一进 prompts_data）
ASSIGN = {
    "ComfyError": "comfy",
    "_get": "comfy", "_post": "comfy", "is_alive": "comfy",
    "load_workflow": "comfy", "build_sdxl_workflow": "comfy",
    "find_nodes": "comfy", "apply_lora": "comfy", "set_input": "comfy",
    "apply_prompt": "comfy", "load_ipadapter_workflow": "comfy",
    "set_reference_image": "comfy", "upload_reference": "comfy",
    "has_reference": "comfy", "queue_prompt": "comfy", "wait_for": "comfy",
    "download_image": "comfy",

    "_match": "prompts_parts", "_strip_conflicting_color": "prompts_parts",
    "character_look": "prompts_parts", "_infer_emotion": "prompts_parts",
    "zh_to_en": "prompts_parts", "_max_words": "prompts_parts",
    "_clean": "prompts_parts", "_scene_sdxl": "prompts_parts",
    "_light_sdxl": "prompts_parts", "_short_light": "prompts_parts",
    "translate_style": "prompts_parts", "_parse_size": "prompts_parts",
    "ref_image_for_shot": "prompts_parts", "list_char_refs": "prompts_parts",
    "model_for_shot": "prompts_parts",

    "build_prompts_sdxl": "prompts_build",
    "build_prompts": "prompts_build",
    "build_prompts_model": "prompts_build",

    "head_is_cut": "checks", "check_image": "checks",

    "generate_one": "generate", "upscale_hires": "generate",
}

TITLES = {
    "prompts_data": ("提示词素材表（纯常量，无逻辑）。\n\n"
                     "为什么单独一个文件：这里有几百行「风格前缀 / 光线 / 材质 /\n"
                     "中文→英文映射」的对照表。改文案的人只想改这些表，\n"
                     "不该被 ComfyUI 的 HTTP 代码干扰。"),
    "prompts_parts": ("提示词拼装的小零件：中文映射、清理、场景与光线片段。\n\n"
                      "这些函数都是纯函数（给定输入必得同样输出），\n"
                      "所以能单独写测试，也方便在别处复用。"),
    "prompts_build": ("提示词拼装的入口（最终拼成一段能直接喂给模型的提示词）。\n\n"
                      "build_prompts 是最长的函数：它要按「角色 + 场景 + 光线 +\n"
                      "风格 + 材质」的顺序拼，还要处理冲突词 —— 拆开会更难读，\n"
                      "所以保持内聚，只把素材表和零件函数挪出去。"),
    "comfy": ("ComfyUI 客户端：连接检测、工作流改写、上传参考图、排队、等结果、下载。\n\n"
              "这一层只跟 ComfyUI 的 HTTP API 打交道，不关心提示词内容。\n"
              "改接口地址/协议找这里；改画风不要来这里。"),
    "checks": ("出图后的质检：切头检测、图片有效性。\n\n"
               "为什么要单独一层：模型经常给出「头被裁掉」的画面，\n"
               "这类问题不检测就会一路带进成片。检测逻辑和生成逻辑分开，\n"
               "也方便以后换模型时单独调阈值。"),
    "generate": ("出图编排：一次生成（含重试/检查）与高清放大。\n\n"
                 "这是对外的主入口，把 comfy 客户端、提示词拼装、质检串起来。"),
}

STDLIB = ["copy", "json", "random", "re", "time", "urllib.parse",
          "urllib.request", "uuid"]


def main():
    src = OLD.read_text(encoding="utf-8")
    tree = ast.parse(src)
    lines = src.split("\n")

    units = {}      # name -> (start, end, source)
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = n.lineno - 1
            while start > 0 and lines[start - 1].lstrip().startswith("#"):
                start -= 1
            units[n.name] = (start, n.end_lineno, "\n".join(lines[start:n.end_lineno]))
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    start = n.lineno - 1
                    while start > 0 and lines[start - 1].lstrip().startswith("#"):
                        start -= 1
                    units[t.id] = (start, n.end_lineno, "\n".join(lines[start:n.end_lineno]))
                    break

    # 每个单元引用了哪些「本文件内定义的名字」
    def used_names(code):
        sub = ast.parse(code) if not code.strip().startswith(("class", "def")) else None
        # 直接解析整段代码（顶层定义本身可解析）
        try:
            t = ast.parse(code)
        except SyntaxError:
            return set()
        out = set()
        for x in ast.walk(t):
            if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load):
                out.add(x.id)
        return out

    home = {}
    for name, mod in ASSIGN.items():
        home[name] = mod
    # 未被 ASSIGN 覆盖的常量 → prompts_data
    const_names = [n for n in units if n.isupper() or (n[0].isupper() and n not in ASSIGN)]
    for name in units:
        if name not in ASSIGN:
            home[name] = "prompts_data"
            print("  常量归入 prompts_data: %s" % name)

    modules = {}
    for name, (s, e, code) in units.items():
        modules.setdefault(home[name], []).append((name, code))

    # 生成每个模块
    PKG.mkdir(parents=True, exist_ok=True)
    for mod, items in modules.items():
        items.sort(key=lambda x: x[0])
        body = "\n\n".join(code for _, code in items)
        local = {n for n, _ in items}
        used = used_names(body)
        need = sorted((used & set(home)) - local)
        by_mod = {}
        for n in need:
            by_mod.setdefault(home[n], []).append(n)

        header = ['# -*- coding: utf-8 -*-', '"""%s"""' % TITLES.get(mod, mod)]
        header += ["import %s" % m for m in STDLIB if re.search(r"\b%s\b" % m.split(".")[0], body)]
        header += ["from pathlib import Path"] if re.search(r"\bPath\b", body) else []
        header += ["", "from .. import config"]
        for m, names in sorted(by_mod.items()):
            header.append("from .%s import (%s)" % (m, ", ".join(sorted(names))))
        (PKG / ("%s.py" % mod)).write_text(
            "\n".join(header) + "\n\n\n" + body + "\n", encoding="utf-8")
        print("  ✅ %-14s %3d 行（%d 个单元，跨模块 import: %s）"
              % (mod + ".py", len((PKG / ("%s.py" % mod)).read_text(encoding="utf-8").split("\n")),
                 len(items), {k: len(v) for k, v in by_mod.items()} or "无"))

    # __init__ 转发层：显式列出全部名字，保证老 import 不变
    order = ["prompts_data", "prompts_parts", "prompts_build", "comfy", "checks", "generate"]
    init = ['# -*- coding: utf-8 -*-',
            '"""图像生成模块（对外 API 与拆分前完全一致）。',
            '',
            '内部按依赖分成 6 个文件：素材表 / 文本零件 / 拼装 / ComfyUI 客户端 /',
            '质检 / 编排。这里是转发层 —— 外面继续 `from manju.image_gen import X`，',
            '不用关心 X 现在住在哪个文件里。',
            '"""']
    for mod in order:
        names = sorted(n for n in home if home[n] == mod)
        init.append("from .%s import (  # noqa: F401" % mod)
        for n in names:
            init.append("    %s," % n)
        init.append(")")
    (PKG / "__init__.py").write_text("\n".join(init) + "\n", encoding="utf-8")
    print()
    print("  ✅ __init__.py 转发 %d 个名字（%d 行）"
          % (len(home), len((PKG / "__init__.py").read_text(encoding="utf-8").split("\n"))))

    OLD.unlink()
    print("  ✅ 删除旧的 image_gen.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
