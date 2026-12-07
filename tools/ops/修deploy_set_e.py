# -*- coding: utf-8 -*-
"""D7 配套：让 deploy.sh 在 `set -euo pipefail` 下不会「因为预期失败而中止」。

背景：原来脚本没有 set -e，备份/复制失败会继续往下跑（危险）；
      但直接加 set -e 又会把原本「允许失败」的命令变成致命错误（更危险）。
      所以必须逐行确认：预期可能失败的，显式 `|| true`。

要改的几类：
    [ -f x ] && cp ...        文件不存在时返回 1 → 改成 if 判断
    body=$(curl ...)          健康检查失败时返回非 0 → 加 || true
    PREV=$(ls ... | sed ...)  没有备份时 ls 失败 → 加 || true
    systemctl status ...      服务停着时返回非 0 → 加 || true
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DEPLOY = Path(r"D:\deepseek文件区\github-it-monitor\deploy.sh")

PAIRS = [
    (
        'body=$(curl -s --max-time 5 "$HEALTH_URL" 2>/dev/null)',
        'body=$(curl -s --max-time 5 "$HEALTH_URL" 2>/dev/null) || true',
        "健康检查的 curl 允许失败",
    ),
    (
        'ls -1dt "$BACKUP_DIR"/*/ 2>/dev/null | tail -n +$((KEEP_BACKUPS + 1)) | xargs -r rm -rf',
        'ls -1dt "$BACKUP_DIR"/*/ 2>/dev/null | tail -n +$((KEEP_BACKUPS + 1)) | xargs -r rm -rf || true',
        "清理旧备份允许失败",
    ),
    (
        'PREV=$(ls -1dt "$BACKUP_DIR"/*/ 2>/dev/null | sed -n 2p)',
        'PREV=$(ls -1dt "$BACKUP_DIR"/*/ 2>/dev/null | sed -n 2p) || true',
        "取上一个备份允许失败",
    ),
    (
        'systemctl status it-monitor --no-pager -n 20',
        'systemctl status it-monitor --no-pager -n 20 || true',
        "最后的状态展示允许失败",
    ),
]

# `[ -f x ] && cp` 形式：文件不存在时整行返回 1，会触发 set -e
IF_AND_LINES = [
    ('[ -f "$APP_DIR/app.py" ]        && cp -p "$APP_DIR/app.py" "$dest/" 2>/dev/null',
     'if [ -f "$APP_DIR/app.py" ]; then cp -p "$APP_DIR/app.py" "$dest/" 2>/dev/null || true; fi'),
    ('[ -f "$APP_DIR/ai_service.py" ] && cp -p "$APP_DIR/ai_service.py" "$dest/" 2>/dev/null',
     'if [ -f "$APP_DIR/ai_service.py" ]; then cp -p "$APP_DIR/ai_service.py" "$dest/" 2>/dev/null || true; fi'),
    ('[ -f "$APP_DIR/probe_agent.py" ]&& cp -p "$APP_DIR/probe_agent.py" "$dest/" 2>/dev/null',
     'if [ -f "$APP_DIR/probe_agent.py" ]; then cp -p "$APP_DIR/probe_agent.py" "$dest/" 2>/dev/null || true; fi'),
    ('[ -d "$APP_DIR/templates" ]     && cp -a "$APP_DIR/templates" "$dest/" 2>/dev/null',
     'if [ -d "$APP_DIR/templates" ]; then cp -a "$APP_DIR/templates" "$dest/" 2>/dev/null || true; fi'),
    ('[ -f "$APP_DIR/.env" ]          && cp -p "$APP_DIR/.env" "$dest/" 2>/dev/null',
     'if [ -f "$APP_DIR/.env" ]; then cp -p "$APP_DIR/.env" "$dest/" 2>/dev/null || true; fi'),
    ('[ -f "$src/app.py" ]        && cp -p "$src/app.py" "$APP_DIR/app.py"',
     'if [ -f "$src/app.py" ]; then cp -p "$src/app.py" "$APP_DIR/app.py" || true; fi'),
    ('[ -f "$src/ai_service.py" ] && cp -p "$src/ai_service.py" "$APP_DIR/ai_service.py"',
     'if [ -f "$src/ai_service.py" ]; then cp -p "$src/ai_service.py" "$APP_DIR/ai_service.py" || true; fi'),
    ('[ -f "$src/probe_agent.py" ]&& cp -p "$src/probe_agent.py" "$APP_DIR/probe_agent.py"',
     'if [ -f "$src/probe_agent.py" ]; then cp -p "$src/probe_agent.py" "$APP_DIR/probe_agent.py" || true; fi'),
    ('[ -d "$src/templates" ]     && cp -a "$src/templates/." "$APP_DIR/templates/"',
     'if [ -d "$src/templates" ]; then cp -a "$src/templates/." "$APP_DIR/templates/" || true; fi'),
    ('[ -f "$src/.env" ]          && cp -p "$src/.env" "$APP_DIR/.env"',
     'if [ -f "$src/.env" ]; then cp -p "$src/.env" "$APP_DIR/.env" || true; fi'),
]


def main():
    t = DEPLOY.read_text(encoding="utf-8")
    n = 0
    for old, new, label in PAIRS:
        if old in t:
            t = t.replace(old, new)
            print("  ✅ %s" % label)
            n += 1
    for old, new in IF_AND_LINES:
        if old in t:
            t = t.replace(old, new)
            n += 1
    print("  ✅ %d 处 [ -f ] && cp 改成 if 块（避免文件缺失导致整个发布中止）" % len(IF_AND_LINES))
    DEPLOY.write_text(t, encoding="utf-8")
    print("  ── deploy.sh %d 行" % len(t.split("\n")))

    # 粗查还有没有裸的 [ ... ] && cmd
    left = [l for l in t.split("\n")
            if l.strip().startswith("[ ") and "&&" in l and "if [" not in l]
    print("  剩余裸 [ ] && 行: %d %s" % (len(left), left[:3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
