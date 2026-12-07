# -*- coding: utf-8 -*-
"""检查 app.py 有没有被脚本重复插入（同一函数定义多次 / 同一路由注册多次）。

为什么怀疑：
    这段时间改了 10 多个脚本往 app.py 里插代码，如果某个锚点脚本跑了两次
    或锚点不唯一，就会出现「同名函数定义两遍」—— Python 不报错，
    后定义的覆盖前面的，但代码里会有一段死代码，且行数异常膨胀。
"""
import ast
import collections
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")


def main():
    src = APP.read_text(encoding="utf-8")
    print("  行数: %d   字节: %d" % (len(src.split("\n")), len(src.encode("utf-8"))))

    tree = ast.parse(src)
    top = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    dup = [k for k, v in collections.Counter(top).items() if v > 1]
    print("  顶层函数: %d 个；重复定义: %s" % (len(top), dup or "无 ✅"))

    allfunc = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    print("  全部函数: %d 个" % len(allfunc))

    BT = chr(34)
    routes = re.findall("@app.route\\(\\s*" + BT + "([^" + BT + "]+)" + BT, src)
    dr = [k for k, v in collections.Counter(routes).items() if v > 1]
    print("  路由: %d 个；重复注册: %s" % (len(routes), dr or "无 ✅"))

    # 检查常见的重复插入特征
    for marker in ["def metrics_text", "def self_check", "def send_webhook_alert",
                   "def get_db_connection", "def ai_settings", "def migrate_ai_key_from_db"]:
        c = src.count(marker)
        flag = "✅" if c == 1 else "❌ 出现 %d 次" % c
        print("  %-32s %s" % (marker, flag))
    return 0


if __name__ == "__main__":
    sys.exit(main())
