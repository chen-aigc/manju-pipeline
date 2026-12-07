# -*- coding: utf-8 -*-
"""让探针自己写日志文件（probe.log），不再依赖 PowerShell 的 Tee 中转。

为什么改：
    bat 里用 `python ... | Tee-Object` 中转，Windows PowerShell 5.1 的
    Tee-Object 没有 -Encoding 参数，写出来是 UTF-16/乱码；
    改用 < 重定向又看不到控制台输出。
    最干净的做法：让探针自己同时写控制台和文件 —— 不依赖任何 shell 特性。

顺带加 1MB 轮转，避免长期运行把日志写爆。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

AGENT = Path(r"D:\deepseek文件区\github-it-monitor\probe_agent.py")

OLD = '''def log(msg):
    print("[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg), flush=True)'''

NEW = '''LOG_PATH = os.path.join(BASE_DIR, "probe.log")
LOG_MAX_BYTES = 1024 * 1024      # 1 MB 后轮转成 probe.log.1


def _rotate_log():
    """超过 1MB 就滚一份旧日志，避免长期运行把磁盘写满。"""
    try:
        if os.path.getsize(LOG_PATH) > LOG_MAX_BYTES:
            backup = LOG_PATH + ".1"
            if os.path.exists(backup):
                os.remove(backup)
            os.replace(LOG_PATH, backup)
    except OSError:
        pass


def log(msg):
    """同时写控制台和 probe.log。

    为什么探针要自己写文件：
        常驻运行时窗口是最小化的，出问题只能看文件；
        让 shell 做 tee 会遇到编码/兼容问题（PowerShell 5.1 的 Tee-Object 没有 -Encoding），
        自己写最稳，也方便用户在页面报「内网不通」时先查日志。
    """
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        _rotate_log()
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\\n")
    except OSError:
        pass          # 日志写不了不能影响探测本身'''


def main():
    t = AGENT.read_text(encoding="utf-8")
    if "LOG_PATH" in t:
        print("  - 已改过")
        return 0
    if OLD not in t:
        raise SystemExit("log 函数锚点不匹配")
    AGENT.write_text(t.replace(OLD, NEW, 1), encoding="utf-8")
    print("  ✅ probe_agent.py：日志同时写控制台和 probe.log（1MB 轮转）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
