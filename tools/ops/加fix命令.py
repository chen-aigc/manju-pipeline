# -*- coding: utf-8 -*-
"""给 CLI 加 `manju fix` 命令（导出/导回人工待办清单）。

为什么要一个独立脚本改 cli.py：
    这个文件 700 行、被多处 import，手工编辑容易切坏缩进；
    脚本里做「定位锚点 → 插入函数 → 插入 parser」可以重复执行且可回滚（有 .bak）。
"""
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

CLI = Path(r"D:\deepseek文件区\manju\src\manju\cli.py")

FUNC = '''
def cmd_fix(args):
    """人工待办闭环：导出清单 → 人工补 → 导回。

    和 Web 界面的「审核」「素材」页读的是同一份数据（todos.json + bad_shots.json），
    只是给命令行/剪辑同学一个能用的表格。
    """
    from .core import fix_queue

    projects_dir = Path(config.PROJECTS_DIR)

    if args.import_:
        applied, ignored, msgs = fix_queue.import_decisions(
            projects_dir, args.name, args.chapter, dry_run=args.dry_run)
        print()
        for m in msgs:
            print("  " + m)
        print()
        head = "  （演练，未写入）" if args.dry_run else "  已应用"
        print("%s %d 项，忽略 %d 项" % (head, applied, ignored))
        if not args.dry_run and applied:
            print("  下一步：只重跑被标记的镜")
            print("    python -m manju.cli run %s --chapter %d --stages image,video,edit"
                  % (args.name, args.chapter))
        return 0

    chapter_dir, count, xlsx, js = fix_queue.export(projects_dir, args.name, args.chapter)
    if not count:
        print("  这个章节没有需要人工处理的项目（todos.json 和 bad_shots.json 都是空的）")
        return 0

    print()
    print("  共 %d 项需要人工处理" % count)
    if xlsx:
        print("  表格：%s" % xlsx)
    print("  数据：%s" % js)
    print()
    print("  怎么填：打开表格，只填「动作」列（重跑 / 人工补 / 跳过）")
    print("  填完执行：python -m manju.cli fix %s --chapter %d --import"
          % (args.name, args.chapter))
    return 0


'''

PARSER = '''
    s = sub.add_parser("fix", help="人工待办：导出清单 → 人工补 → 导回")
    s.add_argument("name")
    s.add_argument("--chapter", type=int, default=1)
    s.add_argument("--import", dest="import_", action="store_true",
                   help="读回填好的表格并应用（默认是导出）")
    s.add_argument("--dry-run", action="store_true", help="配合 --import：只打印不写入")
    s.set_defaults(func=cmd_fix)

'''


def main():
    t = CLI.read_text(encoding="utf-8")
    if "def cmd_fix(" in t:
        print("  - cmd_fix 已存在")
        return 0

    shutil.copy2(CLI, CLI.with_suffix(".py.bak"))

    # 1) 函数插在 cmd_plugins 之前（保持「命令函数集中」的写法）
    anchor = "def cmd_plugins(args):"
    if anchor not in t:
        print("  ⚠️ 找不到 cmd_plugins 锚点")
        return 1
    t = t.replace(anchor, FUNC.lstrip("\n") + anchor, 1)

    # 2) parser 插在 plugins parser 之前
    anchor2 = '    s = sub.add_parser("plugins", help="插件接口规范校验")'
    if anchor2 not in t:
        print("  ⚠️ 找不到 plugins parser 锚点")
        return 1
    t = t.replace(anchor2, PARSER.lstrip("\n") + anchor2, 1)

    CLI.write_text(t, encoding="utf-8")
    print("  ✅ cli.py 加了 cmd_fix + fix 子命令（备份：cli.py.bak）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
