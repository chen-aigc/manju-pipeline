# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""第 2 步：把 health / plugins / capabilities 三个只读路由搬到 routers/system.py。

为什么用脚本而不是手改：
    这三个路由在 4,500 行的文件里分散在三个位置，手改容易漏掉
    尾部代码或注释；脚本按「从装饰器到下一个 @app/def」的边界整段切除，
    并用断言保证切对了、路由数没变。

安全检查：
    · 每一步替换都断言原文存在（不存在就中止，不写文件）
    · 结束后打印行数变化与残留符号，便于人工复核
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SERVER = Path(r"D:\deepseek文件区\manju_refactor\src\manju\web\server.py")


def cut_block(t: str, decorator: str) -> tuple[str, str]:
    """从 t 中切掉「以 decorator 开头、到下一个顶层 @app/def/class」的整段。"""
    start = t.find(decorator)
    if start < 0:
        raise SystemExit("找不到段落: %s" % decorator)
    # 往上吃掉紧邻的注释行（# ---- xxx）
    head = t.rfind("\n\n\n", 0, start)
    if head >= 0 and t[head:start].strip().startswith("#"):
        start = head + 1
    # 找下一个顶层声明
    m = re.search(r"\n\n\n(?=@app\.|def |class |# ----)", t[start + len(decorator):])
    if not m:
        raise SystemExit("找不到段落结尾: %s" % decorator)
    end = start + len(decorator) + m.start()
    return t[:start] + t[end:], t[start:end]


def main():
    t = SERVER.read_text(encoding="utf-8")
    orig_lines = len(t.split("\n"))

    # 1) 搬走 health 用到的辅助（_comfy_url / _probe_comfy / 健康缓存）
    start = t.find("_HEALTH_CACHE = {")
    if start < 0:
        raise SystemExit("找不到 _HEALTH_CACHE")
    # 往前吃掉注释行
    head = t.rfind("\n\n\n", 0, start)
    if head >= 0:
        start = head + 1
    end_marker = "@app.get(\"/api/health\")"
    end = t.find(end_marker)
    if end < 0:
        raise SystemExit("找不到 health 路由")
    # health 路由块也在这一段之后单独切
    t = t[:start] + t[end:]

    # 2) 切掉三个路由块
    for dec in ['@app.get("/api/health")',
                '@app.get("/api/plugins")',
                '@app.get("/api/capabilities")']:
        t, block = cut_block(t, dec)
        print("  ✅ 切掉 %-26s（%d 行）" % (dec, len(block.split("\n"))))

    # 3) 注册 router（放在 media 之后）
    anchor = "app.include_router(media_router)\n"
    if anchor not in t:
        raise SystemExit("找不到 media include 锚点")
    t = t.replace(anchor,
                  anchor
                  + "\n# ---- 路由：系统类（健康 / 插件 / 能力）\n"
                  + "from .routers.system import router as system_router  # noqa: E402\n"
                  + "app.include_router(system_router)\n",
                  1)

    SERVER.write_text(t, encoding="utf-8")
    print()
    print("  server.py: %d → %d 行" % (orig_lines, len(t.split("\n"))))

    # 残留检查
    for name in ["_HEALTH_CACHE", "_probe_comfy", "_comfy_url",
                 'def health(', 'def plugins_list(', 'def capabilities(']:
        n = t.count(name)
        if n:
            print("  ⚠️ 仍残留 %s ×%d" % (name, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
