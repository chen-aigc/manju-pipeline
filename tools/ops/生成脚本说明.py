# -*- coding: utf-8 -*-
r"""生成 docs/脚本使用说明.md：每个脚本怎么跑、会不会改东西。

为什么需要单独一份（文件说明.md 已经列了每个文件干什么）：
    文件说明回答「这文件是干嘛的」；
    这份回答「我现在能不能跑它、跑了会不会出事」。

    165 个 tools/ops 脚本里混着三类完全不同的东西：
        · 天天要跑的（一键回归、推送前检查）
        · 一次性修数据的（跑第二遍可能出错）
        · 别跑的（历史归档、实验脚本）
    不标清楚，下次手一抖就把「清理MySQL测试数据」当检查脚本跑了。

分类规则（自动 + 覆盖表）：
    只读  = 名字里含 检查/核实/核查/扫/查/验证/测/体检/清点/核对/统计/报告
    会改  = 含 清理/删/修/改/补/重写/安装/配置/同步/生成/统一/对齐/接入/搬/拆/迁移/加
    危险  = 显式清单（删数据、改账号、装服务、杀进程）
    其余  = 未分类（要人工看 docstring）
"""
import ast
import re
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=SyntaxWarning)

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")
OUT = R / "docs/脚本使用说明.md"
OPS = R / "tools/ops"
TESTS = R / "tools/tests"
LAUNCH = R / "tools/launch"

# 显式覆盖：自动分类容易错的关键脚本（宁可写得保守）
OVERRIDE = {
    "一键回归.py": ("只读", "跑全量自检，不改代码；会临时起服务/写临时项目再清掉"),
    "推送前检查.py": ("只读", "文档数字 + 全量测试 + ruff + 仓库卫生"),
    "注释密度检查.py": ("只读", "量注释率与 docstring 覆盖率"),
    "核实文档数字.py": ("只读", "对比文档里的数字与代码实际值"),
    "本地体检.py": ("只读", "本机环境自检"),
    "扫描类": ("只读", "扫一遍并打印结果"),
    "MySQL体检报告.py": ("只读", "21 项安全检查，只读不写库"),
    "清理多余mysqld进程.py": ("危险", "会 taskkill 多余 mysqld；加 --check 只报告"),
    "MySQL安全加固.py": ("危险", "改 my.ini + 改 root/应用账号密码 + 重启 MySQL"),
    "MySQL安全收尾_ACL与清密码.py": ("危险", "改文件 ACL、清仓库里的明文密码"),
    "MySQL设密码走共享内存.py": ("危险", "改账号密码，需停库"),
    "MySQL设密码走维护模式.py": ("危险", "改账号密码，需停库（已被上一条取代）"),
    "安装便携MySQL.py": ("危险", "解压 + 初始化数据目录 + 建库建账号"),
    "配置MySQL开机自启.py": ("会改", "写启动文件夹快捷方式 + 立即拉起 mysqld"),
    "清理MySQL测试数据.py": ("会改", "删 MySQL 与 SQLite 里的测试行"),
    "清理MySQL测试污染.py": ("会改", "删被测试污染的行 + 给 conftest 打补丁"),
    "同步账本到MySQL.py": ("会改", "把 SQLite 账本写进 MySQL（幂等）"),
    "裁剪MySQL的daily多余天数.py": ("会改", "删 MySQL daily 里多余的天"),
    "修复daily汇总表.py": ("会改", "按 calls 明细重算 daily"),
    "验证MySQL汇总链路.py": ("会改", "插一条测试上报再查，验完要用清理脚本清掉"),
    "验证MySQL汇总链路_旧.py": ("会改", ""),
    "生成文件说明.py": ("会改", "重写 docs/文件说明.md"),
    "统一用例数.py": ("会改", "改 5 份文档里的用例数"),
    "同步routers文档.py": ("会改", "改文档里的 routers 模块表/行数"),
    "分批提交注释与BOM.py": ("危险", "直接 git commit 两次"),
    "删除测试残留.py": ("会改", "删 projects/__* 测试目录"),
}

DANGER_WORDS = ("清理MySQL", "安装便携", "安全加固", "设密码", "杀", "taskkill",
                "删除", "清空", "truncate", "drop")
READ_WORDS = ("检查", "核实", "核查", "扫", "查", "验证", "测", "体检",
              "清点", "核对", "统计", "报告", "监控")
WRITE_WORDS = ("清理", "删", "修", "改", "补", "重写", "安装", "配置", "同步",
               "生成", "统一", "对齐", "接入", "搬", "拆", "迁移", "加")


def first_para(path: Path) -> str:
    try:
        t = path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(t)
        doc = ast.get_docstring(tree) or ""
        lines = []
        for line in doc.strip().split("\n"):
            if not line.strip():
                break
            lines.append(line.strip())
        return re.sub(r"\s+", " ", " ".join(lines))[:90]
    except Exception:  # noqa: BLE001
        return ""


JOB_WORDS = ("简历", "复盘", "材料", "问答", "面试", "docx", "作品",
             "清单", "封面", "求职", "掘金", "展示图", "文档", "手册")


def classify(name: str) -> tuple[str, str]:
    """判定脚本安全性。

    判定顺序很重要（踩过）：先危险 → 再求职材料 → 再「会改」 → 最后才「只读」。
    一开始把「只读」放最前，结果 修体检报告最后两处.py（含「体检」）
    被当成只读脚本 —— 它其实会改文件。名字里同时有「修」和「体检」时，
    「修」才是主要动作。
    """
    if name in OVERRIDE:
        return OVERRIDE[name]
    stem = name[:-3] if name.endswith(".py") else name

    if any(w in stem for w in DANGER_WORDS):
        return ("危险", "会改配置/账号/数据，跑前看 docstring")
    if any(w in stem for w in JOB_WORDS):
        return ("求职材料", "改的是求职材料/文档，不动代码")
    if any(w in stem for w in WRITE_WORDS):
        return ("会改", "会写文件或改代码，通常只跑一次")
    if any(w in stem for w in READ_WORDS):
        return ("只读", "读一遍并打印结果")
    return ("未分类", "看 docstring")


def main():
    now = time.strftime("%Y-%m-%d %H:%M")
    out = [
        "# 脚本使用说明",
        "",
        "**每个脚本怎么跑、会不会改东西。** 文件作用是干什么的见 "
        "[文件说明.md](文件说明.md)。",
        "",
        f"> 本文由 `tools/ops/生成脚本说明.py` 生成（{now}）。",
        "> 「安全性」是自动分类 + 显式覆盖，**跑之前请扫一眼那个脚本的 docstring**：",
        "> 标「危险」的一定会改配置/账号/数据；标「只读」的随便跑。",
        "",
        "---",
        "",
        "## 一、常用的三条流程",
        "",
        "```powershell",
        "# 每天开工：直接起服务（或双击 tools\\launch\\一键启动.bat）",
        "python -m manju.web.server",
        "",
        "# 改完代码：全量自检（静态 + 接口 + 功能 + 数据库体检）",
        "python tools\\一键回归.py",
        "",
        "# 准备推送：文档数字 + 全量测试 + ruff + 仓库卫生（pre-push 钩子也是它）",
        "python tools\\ops\\推送前检查.py",
        "```",
        "",
        "## 二、一次运行入口（tools/ 与 tools/launch/）",
        "",
        "| 脚本 | 怎么跑 | 作用 | 安全性 |",
        "|---|---|---|---|",
        "| `tools/一键回归.py` | `python tools\\一键回归.py` | 静态/接口/功能/数据库四段自检 | 只读（会临时起服务） |",
        "| `tools/pre_push.sh` | 由 `.git/hooks/pre-push` 调用 | 推送前门禁模板 | 只读 |",
        "| `tools/launch/一键启动.bat` | 双击 | 起 Web 服务并开浏览器 | 只读 |",
        "| `tools/launch/一键安装.bat` | 双击 | 建虚拟环境 + 装依赖 | 会改（装依赖） |",
        "| `tools/launch/一键配置.bat` | 双击 | 引导写 `.env` | 会改（写 .env） |",
        "| `tools/launch/检查配置.bat` | 双击 | 检查 .env / 依赖 / 端口 | 只读 |",
        "| `tools/launch/收紧权限.bat` | 双击（管理员） | 收紧 .env 等项目文件 ACL | 会改（权限） |",
        "| `tools/launch/放行防火墙.bat` | 双击（管理员） | 放行 8501 端口 | 会改（防火墙） |",
        "| `tools/launch/启动MySQL.bat` | 双击 | 拉起便携版 MySQL（已在跑则退出） | 会改（起进程） |",
        "",
        "---",
        "",
    ]

    # 分类收集 ops 脚本
    groups = {"只读": [], "会改": [], "求职材料": [], "危险": [], "未分类": []}
    for p in sorted(OPS.glob("*.py")):
        kind, note = classify(p.name)
        groups[kind].append((p.name, first_para(p), note))

    titles = {
        "求职材料": ("四·附、求职材料类（改简历/复盘/文档，不动代码）",
                      "这些脚本改的是简历、复盘、问答材料、docx —— 对代码零影响。"
                      "跑之前确认 git 里没它们的未提交改动就行。"),
        "只读": ("三、只读检查类（随便跑，不产生副作用）",
                 "这些脚本只读代码/数据/配置，跑多少次都不会改变仓库状态。"
                 "日常自检、核对数字、扫风险都用它们。"),
        "会改": ("四、会改东西的（跑前看清作用，通常只跑一次）",
                 "写文件、改代码、动数据。多数是「一次性修复脚本」，"
                 "同一个问题修完就不该再跑第二遍。"),
        "危险": ("五、危险：会改配置 / 账号 / 数据 / 进程",
                 "**这些会真的动系统状态**：改 MySQL 配置和密码、删数据、杀进程。"
                 "跑之前务必读该文件的 docstring，并确认当前是你要操作的机器。"),
        "未分类": ("六、未分类（人工判断）",
                   "自动规则没认出来的，跑前一定看 docstring。"),
    }
    for kind in ("只读", "会改", "求职材料", "危险", "未分类"):
        items = groups[kind]
        if not items:
            continue
        title, intro = titles[kind]
        out += ["## " + title, "", intro, "",
                "| 脚本 | 作用 | 注意 |", "|---|---|---|"]
        for name, doc, note in items:
            out.append("| [%s](../tools/ops/%s) | %s | %s |"
                       % (name, name, doc or "（无 docstring）", note))
        out += ["", ""]

    # tools/tests
    if TESTS.exists():
        out += ["## 七、实验 / 测量脚本（tools/tests/，42 个）", "",
                "这些是**当时为了验证某个猜测**写的一次性实验：测音色、测画质、"
                "测并发、测上报链路。它们依赖外部服务（ComfyUI / 火山 / 方舟）或账号，"
                "**现在跑大概率跑不通**，留着是为了能查到「当初怎么测的」。", "",
                "| 脚本 | 作用 |", "|---|---|"]
        for p in sorted(TESTS.glob("*.py")):
            out.append("| [%s](../tools/tests/%s) | %s |"
                       % (p.name, p.name, first_para(p) or "（无 docstring）"))
        out += ["", ""]

    # archive
    arch = R / "tools/archive"
    if arch.exists():
        cnt = len(list(arch.rglob("*.py")))
        out += ["## 八、历史归档（tools/archive/，%d 个）" % cnt, "",
                "**不要跑。** 这里是一次性改数据/改代码的历史脚本，"
                "路径和函数名早就变了，跑起来只会出错或改坏东西。",
                "留着唯一的意义：查「当初某次改动是怎么做的」。",
                "按子目录看：[文件说明.md](文件说明.md) 的「五·附、tools/archive」一节。", ""]

    out += ["---", "",
            "## 九、想加新脚本时", "",
            "1. 放 `tools/ops/`，文件名用中文动词开头（`检查`/`生成`/`同步`…），"
            "一眼能看出是不是只读",
            "2. 顶部 docstring 写清「为什么需要它、踩过什么坑」（见 [开发规范.md](开发规范.md)）",
            "3. 如果是「会改东西」的，**加一句安全约束**（比如「只删测试数据」）",
            "4. 跑一遍 `python tools/ops/生成脚本说明.py` 和 `python tools/ops/生成文件说明.py`",
            ""]

    OUT.write_text("\n".join(out), encoding="utf-8")
    total = sum(len(v) for v in groups.values()) + len(list(TESTS.glob("*.py"))) if TESTS.exists() else 0
    print("  ✅ 生成 %s" % OUT.relative_to(R))
    print("     ops 脚本 %d 个（只读 %d / 会改 %d / 求职材料 %d / 危险 %d / 未分类 %d）"
          % (sum(len(v) for v in groups.values()), len(groups["只读"]),
             len(groups["会改"]), len(groups["求职材料"]),
             len(groups["危险"]), len(groups["未分类"])))
    print("     文档 %d 行" % len(OUT.read_text(encoding="utf-8").split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
