# -*- coding: utf-8 -*-
"""给今天搬/新写的、缺 docstring 的函数补上「为什么」型注释。

项目的注释约定（写在这里，免得以后跑偏）：
    · 函数 docstring 写「为什么需要它 / 不这么写会怎样」，不写「它做什么」
    · 名字已经说明「做什么」的（read_json），就写边界条件和踩过的坑
    · 一次性/私有的小函数可以只有一行，但不能没有

插入方式：用 ast 定位函数体第一条语句的行号，把 docstring 插在它前面，
保持原缩进；每插一个都回读确认。
"""
import ast
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")

DOCS = {
    "src/manju/config.py": {
        "_load_env": (
            "读 .env 填进 os.environ（已存在的环境变量不覆盖）。\n\n"
            "为什么自己写而不是用 python-dotenv：\n"
            "    只有一个场景（本地开发读 .env），引依赖不值当；\n"
            "    另外生产环境是靠真实环境变量注入的，读不到 .env 也不该报错。"
        ),
        "ensure_dirs": (
            "确保数据目录存在（启动时调一次）。\n\n"
            "为什么集中在这里建：之前每个模块自己 mkdir，\n"
            "有的写 parents=True 有的没写，换个启动顺序就 FileNotFoundError。"
        ),
    },
    "src/manju/web/helpers.py": {
        "read_json": (
            "读 JSON，失败返回 default（不抛异常）。\n\n"
            "为什么吞异常：这些文件是上一阶段工序写的中间产物，\n"
            "读的时候可能正被写、可能被手工改坏；一个坏文件不该让整个页面 500，\n"
            "返回默认值让界面显示「暂无数据」更合理。"
        ),
        "fmt_ts": (
            "把时间戳格式化成「2026-12-06 02:41」。\n\n"
            "为什么不用 datetime.fromtimestamp(...).strftime：\n"
            "这里只要本机时区，少一次对象创建；而且在 Windows 上\n"
            "localtime 对 0 值返回空串更可控（界面上显示空白比显示 1970 好）。"
        ),
        "name_quote": (
            "把项目名编码成能放进 URL 的形式（中文名必需）。\n\n"
            "为什么单独包一层：封面图地址是拼出来的 <img src=\"/media/...\">，\n"
            "中文项目名不编码会被浏览器截断，缩略图 404。"
        ),
        "guess_kind": (
            "按扩展名猜素材类型（image / video / audio / other）。\n\n"
            "为什么按扩展名而不是嗅探文件头：\n"
            "这里只是给人工归位时排序用的粗分类，猜错代价很小；\n"
            "嗅探要读文件头，几十个素材会明显拖慢待认领列表。"
        ),
    },
    "src/manju/web/routers/projects.py": {
        "list_projects": (
            "项目列表（带封面、集数、最近更新时间）。\n\n"
            "为什么这里自己扫目录而不是查索引文件：\n"
            "项目是「用户手工建的目录」，没有登记表；扫一遍 projects/ 最可靠，\n"
            "代价是每次都要 stat 一遍 —— 项目数量在几十个量级，可接受。"
        ),
        "project_detail": (
            "单个项目的详情（各集状态汇总）。\n\n"
            "读的是每集 state.json 的 ok/stage/progress，缺文件就按「未开始」算，\n"
            "不因为某一集坏了让整个项目页打不开。"
        ),
        "chapter_detail": (
            "单集详情：state / cost / 镜头列表 / 成片地址。\n\n"
            "这是界面点击次数最多的接口，所以把所有要展示的东西一次拼好返回，\n"
            "避免前端连发 5 个请求（首屏慢，也更容易撞限流）。"
        ),
        "delete_chapter": (
            "删除某一集（软删除，进回收站）。\n\n"
            "为什么不直接删：删错了能还原 —— 一集重跑要 30 分钟 + ¥93，\n"
            "而回收站多占的磁盘清理一次就回来了。"
        ),
        "rename_project": (
            "重命名项目目录（连带更新内部引用）。\n\n"
            "必须同时改 state.json 里的 project 字段和 cost 记录里的 project，\n"
            "否则历史账本会指向一个不存在的项目名，报表里对不上。"
        ),
        "chapter_logs": (
            "这一集的运行日志（tail 最后 N 行）。\n\n"
            "为什么后端读而不是让前端直接拿文件：日志在服务器数据目录里，\n"
            "前端拿不到；而且大文件直接返回会拖死浏览器，这里做截断。"
        ),
    },
    "src/manju/web/routers/memory.py": {
        "get_memory": (
            "读一个项目的记忆库（角色 / 道具 / 世界观 / 视觉 / 剧情）。\n\n"
            "为什么把空分区也返回：前端按固定区块渲染，缺字段会显示 undefined；\n"
            "统一给空对象，界面逻辑就不用到处判空。"
        ),
        "delete_character": (
            "删一个角色（同时清理它在各镜头里的引用）。\n\n"
            "为什么不是简单地从 characters 里 pop：\n"
            "镜头里留着 character 名会变成「幽灵角色」，重跑时找不到设定会静默降级。"
        ),
        "delete_prop": (
            "删一个道具（同样要清理镜头里的引用）。\n\n"
            "道具和角色一样，被镜头引用着；只删定义会让后续阶段拿不到外观描述。"
        ),
        "add_prop": (
            "新增道具（重名则更新）。\n\n"
            "为什么允许重名当更新：界面上的「加道具」和「改道具」是同一个表单，\n"
            "让后端按名字幂等，比让前端判断「这是新增还是修改」少一条分支。"
        ),
    },
    "tests/test_usage_mysql.py": {
        "test_配置项存在且默认关闭": (
            "配置项必须存在且是布尔 —— 防止有人把它改成字符串 \"1\"/\"0\" 后判断全真。"
        ),
        "test_关闭时_health_报告未启用": (
            "默认关闭时健康检查只回 enabled:false，界面据此不显示 MySQL 区块。"
        ),
        "test_关闭时_插入直接返回_False": (
            "关闭镜像时插入是纯空操作，不能去连库（否则单机用户也会卡 3 秒超时）。"
        ),
        "test_关闭时_镜像本机记录不抛异常": (
            "镜像入口必须吞掉一切异常：记账失败不能拖垮跑任务（这是项目一贯原则）。"
        ),
        "test_record_在关闭镜像时照常记账": (
            "回归保护：加了镜像之后，原来的本地记账行为一点都不能变。"
        ),
    },
}


def insert_docstring(path: Path, name: str, doc: str) -> bool:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            body0 = node.body[0]
            if isinstance(body0, ast.Expr) and isinstance(body0.value, ast.Constant) \
                    and isinstance(body0.value.value, str):
                return False  # 已有
            lines = src.split("\n")
            # 函数体缩进
            indent = " " * (body0.col_offset)
            insert_at = body0.lineno - 1
            block = ['%s"""%s"""' % (indent, doc)]
            lines[insert_at:insert_at] = block
            path.write_text("\n".join(lines), encoding="utf-8")
            return True
    return False


def main():
    """按「为什么」的口径给缺失的 docstring 补上，用 ast 定位插入点。"""
    total = 0
    for rel, mapping in DOCS.items():
        p = R / rel
        if not p.exists():
            print("  ⚠️ 文件不存在: %s" % rel)
            continue
        n = 0
        for name, doc in mapping.items():
            try:
                if insert_docstring(p, name, doc):
                    n += 1
            except SyntaxError as exc:
                print("  ❌ %s 改坏了语法: %s" % (rel, exc))
                return 1
        ast.parse(p.read_text(encoding="utf-8"))  # 语法校验
        print("  ✅ %-42s 补 %d 个 docstring" % (rel.replace("src/manju/", ""), n))
        total += n
    print()
    print("  共补 %d 个" % total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
