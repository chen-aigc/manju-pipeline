# -*- coding: utf-8 -*-
r"""生成 docs/文件说明.md：每个文件干什么、什么时候该看它。

为什么用脚本生成而不是手写：
    这个仓库有 100+ 个 .py 文件，手写一份「文件说明」三天就过期。
    生成的好处是：数字（行数 / 路由数 / 用例数）和文件清单永远跟代码一致；
    变化只在「一句话作用」，而那句话直接取模块 docstring 的第一段 ——
    docstring 本来就是给我们自己看的，等于一份说明两处复用。

生成的判据：
    · 作用 = 模块 docstring 的第一段（首个空行之前）
    · 标注 = 自动识别：路由模块（有 @router）/ 入口（有 __main__）/
             测试 / 一次性脚本（tools/ops 下没有 CLAI 参数的）
    · 目录顺序固定：先源码分层，再工具，再测试，最后文档
"""
import ast
import re
import sys
import time
import warnings

warnings.filterwarnings("ignore", category=SyntaxWarning)
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
OUT = R / "docs/文件说明.md"

# 目录 → (标题, 说明)
SECTIONS = [
    ("src/manju", "一、源码：顶层模块",
     "程序入口、配置、以及「按能力划分」的顶层模块。"),
    ("src/manju/core", "二、源码：核心层 core/",
     "决定「什么时候做什么、失败了怎么办」。所有业务逻辑在这里，插件和服务层都调它。"),
    ("src/manju/core/game", "二·附、core/game（推理游戏子模块）",
     "和漫剧管线无关的独立小模块，用于演示「同一套架构能跑别的业务」。"),
    ("src/manju/core/taskflow", "二·附2、core/taskflow（通用运行时）",
     "多步任务的公共骨架：Step/Runner + 状态持久化 + 重试降级 + 人工确认 + 成本核算。"),
    ("src/manju/plugins", "三、源码：插件层 plugins/",
     "把外部能力（模型 / 服务）包装成统一接口。换供应商只加/换这里的文件。"),
    ("src/manju/web", "四、源码：服务层 web/",
     "FastAPI 应用：server.py 装配 + routers/ 按域分路由 + 公共设施。"),
    ("src/manju/web/routers", "四·附、web/routers（路由模块）",
     "按 URL 域拆分；新接口加到这里，不要往 server.py 加。"),
    ("src/manju/image_gen", "四·附2、image_gen（出图包）",
     "出图的四层：素材表 → 文本零件 → 拼装 → ComfyUI 客户端 / 质检 / 编排。"),
    ("src/manju/core/orchestrator", "四·附3、core/orchestrator（编排包）",
     "按管线阶段拆的 mixin：base + script/image/media/edit/extras。"),
    ("tools", "五、工具：tools/",
     "一键脚本与运维工具。名字带「一键」的是日常入口，其余按需查。"),
    ("tests", "六、测试：tests/",
     "按「防什么事故」组织。改代码后跑全量（pytest tests/）。"),
    ("docs", "七、文档：docs/",
     "面向人的说明。改代码影响数字时同一次提交里改对应文档。"),
]


ROOT_NOTES = {
    "pyproject.toml": "项目元数据：包信息 / pytest 配置 / ruff 配置",
    "ruff.toml": "lint 规则（行宽、忽略项）",
    "requirements.txt": "运行依赖（人工维护，宽松版本）",
    "requirements.lock": "运行依赖的锁定版本（可重现安装）",
    "requirements-optional.txt": "可选依赖（本地出图 / GPU 相关）",
    "AGENTS.md": "给 AI 助手的 5 条硬规矩（完整版见 docs/开发规范.md）",
    "安装教程.md": "安装教程（给朋友看的版本，零基础）",
    "本地出图配置.md": "本地 ComfyUI 出图配置（可选，需要显卡）",
}

def first_para(doc: str) -> str:
    """取 docstring 第一段（到空行为止），压成一行。"""
    if not doc:
        return ""
    lines = []
    for line in doc.strip().split("\n"):
        if not line.strip():
            break
        lines.append(line.strip())
    text = " ".join(lines)
    return re.sub(r"\s+", " ", text)[:120]


def describe(p: Path) -> dict:
    """返回 {lines, what, mark}。"""
    try:
        t = p.read_text(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return {"lines": 0, "what": "（读不了）", "mark": ""}
    n = len(t.split("\n"))
    what, mark = "", ""

    if p.suffix == ".py":
        try:
            tree = ast.parse(t)
            what = first_para(ast.get_docstring(tree) or "")
            routes = t.count("@router.") + t.count("@app.get(") + t.count("@app.post(")
            if routes:
                mark = "%d 个路由" % routes
            if '__name__ == "__main__"' in t:
                mark = (mark + " / " if mark else "") + "可单独运行"
            if p.parent.name == "tests" or p.name.startswith("test_"):
                mark = "测试"
        except SyntaxError:
            what = "（语法错误）"
    elif p.suffix == ".md":
        # markdown 取第一个标题
        m = re.search(r"^#\s+(.+)$", t, re.M)
        what = m.group(1).strip() if m else ""
    elif p.suffix in (".bat", ".ps1", ".sh", ".cmd"):
        first = next((l.strip() for l in t.split("\n")
                      if l.strip() and not l.strip().startswith(("@", "rem", "#", "chcp", "title"))), "")
        what = first.lstrip("^: ")[:100]
    elif p.suffix in (".json", ".yml", ".yaml"):
        what = "配置文件" if p.name != "package.json" else "前端构建配置"
    else:
        what = ""

    return {"lines": n, "what": what, "mark": mark}


def collect_sections():
    """返回 [(root, title, intro)]：先固定顺序，再自动补齐插件/工具的子目录。

    为什么自动补：plugins/ 下有 7 个能力子包、tools/ 下有 ops/tests/launch，
    手写一份清单三天就漏。这里按目录扫描，新加一个插件目录自动出现在文档里。
    """
    out = list(SECTIONS)
    covered = {str(Path(r)).replace(chr(92), "/") for r, _t, _i in SECTIONS}

    # src/manju 下的其它顶层子包（如 headlock）：不在固定清单里的自动补一节
    src_root = R / "src/manju"
    if src_root.exists():
        for d in sorted(x for x in src_root.iterdir()
                        if x.is_dir() and not x.name.startswith("__")):
            rel = str(d.relative_to(R)).replace(chr(92), "/")
            if rel in covered:
                continue
            out.append((rel, "一·附、src/manju/%s（子包）" % d.name,
                        "该子包内的模块，作用见各文件 docstring。"))

    # plugins 下的能力子包
    plug = R / "src/manju/plugins"
    if plug.exists():
        for d in sorted(p for p in plug.iterdir()
                        if p.is_dir() and not p.name.startswith("__")):
            rel = str(d.relative_to(R)).replace(chr(92), "/")
            if rel in covered:
                continue
            out.append((rel, "三·附、plugins/%s（能力插件）" % d.name,
                        "把 %s 这一种能力的不同供应商包装成同一接口；加供应商 = 加一个文件。"
                        % d.name))

    # tools 下的子目录（archive 单独说明，其余按目录列）
    tools = R / "tools"
    if tools.exists():
        for d in sorted(p for p in tools.iterdir()
                        if p.is_dir() and not p.name.startswith("__")):
            rel = str(d.relative_to(R)).replace(chr(92), "/")
            if rel in covered:
                continue
            if d.name == "archive":
                intro = ("历史脚本归档：曾经用来一次性修数据/改文件的，**不要直接跑**。"
                         "留着是为了能查到「当初怎么改的」。")
                title = "五·附、tools/archive（历史脚本，仅供参考）"
            else:
                intro = "该目录下的一次性/辅助脚本。"
                title = "五·附、%s" % rel.replace("\\", "/")
            out.append((rel, title, intro))
    return out


def main():
    out = [
        "# 文件说明",
        "",
        "**每个文件干什么、什么时候该看它。**",
        "",
        f"> 本文由 `tools/ops/生成文件说明.py` 生成。",
        "> 「作用」一栏取自模块 docstring 第一段 —— 想改说明就去改那个文件的 docstring，",
        "> 别直接改这份文档（下次生成会覆盖）。",
        "",
        "---",
        "",
    ]

    total_files = 0
    total_lines = 0
    # 章节排序：按标题里的中文序号（一、二、三…），带「·附」的排在本序号之后。
    # 这样「三·附 plugins/*」会跟在「三、插件层」后面，而不是被追加到文末。
    rank = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8}

    def _key(item):
        title = item[1]
        head = title.split("、")[0]
        import re as _re
        m = _re.search(r"附(\d*)", head)
        return (rank.get(head[:1], 99),
                0 if "附" not in head else 1,
                int(m.group(1)) if (m and m.group(1)) else 0,
                title)

    for root_rel, title, intro in sorted(collect_sections(), key=_key):
        root = R / root_rel
        if not root.exists():
            continue
        exts = {".py"} if root_rel != "docs" else {".md"}
        if root_rel.startswith("tools") or root_rel == "tools":
            exts = {".py", ".bat", ".ps1", ".sh"}
        if root_rel.startswith("tools/archive"):
            exts = {".py"}
        # archive 的脚本都在子目录里，要递归；其它目录只列本层
        recursive = root_rel.startswith("tools/archive")
        pattern = "**/*" if recursive else "*"
        files = sorted([p for p in root.glob(pattern)
                        if p.suffix in exts and p.is_file()])
        if not files:
            continue

        # archive 只给「按子目录汇总」，不逐文件列 —— 它是历史垃圾场，
        # 逐文件列会让这份文档多出 370 行噪声，反而找不到真正要看的东西。
        if recursive:
            out += ["## " + title, "", intro, "",
                    "| 子目录 | 脚本数 | 行数 |", "|---|---|---|"]
            groups = {}
            for p in files:
                key = p.parent.relative_to(root).as_posix() or "(根)"
                g = groups.setdefault(key, [0, 0])
                g[0] += 1
                g[1] += describe(p)["lines"]
                total_files += 1
                total_lines += describe(p)["lines"]
            for key in sorted(groups):
                n, ln = groups[key]
                out.append("| `%s` | %d | %d |" % (key, n, ln))
            out += ["", "> 需要看某个历史脚本做了什么，直接打开那个文件看顶部 docstring。", ""]
            continue

        out += ["## " + title, "", intro, "",
                "| 文件 | 行数 | 作用 | 备注 |", "|---|---|---|---|"]
        for p in files:
            d = describe(p)
            total_files += 1
            total_lines += d["lines"]
            out.append("| `%s` | %d | %s | %s |"
                       % (str(p.relative_to(R)).replace("\\", "/"),
                          d["lines"], d["what"] or "（无 docstring）", d["mark"]))
        out += ["", ""]

    # 顶层文件
    out += ["## 八、仓库根目录", "",
            "| 文件 | 行数 | 作用 |", "|---|---|---|"]
    for p in sorted(R.glob("*")):
        if p.is_file() and p.suffix in (".md", ".txt", ".toml", ".cfg", ".ini", ".lock"):
            d = describe(p)
            total_files += 1
            total_lines += d["lines"]
            what = ROOT_NOTES.get(p.name) or d["what"] or "仓库根文件"
            out.append("| %s | %d | %s |"
                       % (p.name, d["lines"], what))
    out += ["", ""]

    out += ["---", "",
            "## 怎么快速找文件", "",
            "| 想干的事 | 去哪 |",
            "|---|---|",
            "| 加一个新接口 | `src/manju/web/routers/<域>.py`（找同前缀的模块） |",
            "| 换模型 / 加供应商 | `src/manju/plugins/<能力>/` |",
            "| 改某阶段的业务逻辑 | `src/manju/core/orchestrator/stages_*.py` |",
            "| 改提示词 / 画风 | `src/manju/image_gen/prompts_*.py` |",
            "| 改账本 / 成本计算 | `src/manju/core/cost.py`、`core/usage_db/` |",
            "| 改前端 | `src/manju/web/static/app/`（模块化版） |",
            "| 跑一次全面自检 | `python tools/一键回归.py` |",
            "| 推送前自检 | `python tools/ops/推送前检查.py` |",
            "| 数据库体检 | `python tools/ops/MySQL体检报告.py` |",
            "",
            "---",
            "",
            f"**统计**：本文覆盖 {total_files} 个文件 / 合计 {total_lines:,} 行。",
            ""]

    OUT.write_text("\n".join(out), encoding="utf-8", newline="\n")
    print("  ✅ 生成 %s（%d 个文件 / %d 行统计）"
          % (OUT.relative_to(R), total_files, total_lines))
    print("     文档本身 %d 行" % len(OUT.read_text(encoding='utf-8').split('\n')))
    return 0


if __name__ == "__main__":
    sys.exit(main())
