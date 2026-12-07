# -*- coding: utf-8 -*-
"""把「脚本里不许硬编码 token」这条教训写进开发规范和 AGENTS.md。

背景（2026-12-07）：
    tools/ops/查看监控CI日志.py 第 9 行写死了 GitHub PAT，
    git push 时被 GitHub Push Protection 在服务端拒绝（GH013: Push cannot contain secrets）。
    关键是——那时已经 commit 了，必须 reset --mixed 重写历史才能推，
    代价远大于一开始就用环境变量。

写入内容：
    docs/开发规范.md  §六 安全约定：新增第 7、8 条
    AGENTS.md         第 5 条补一句「脚本里也不许硬编码」
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SPEC = Path(r"D:\deepseek文件区\manju\docs\开发规范.md")
AGENTS = Path(r"D:\deepseek文件区\manju\AGENTS.md")

NEW_RULES = """6. 密码类配置**只在 `.env` 与 icacls 收紧的本地文件里**，代码里用 `<见 .env>` 占位

7. **脚本里也不许硬编码 token / 密码 / 密钥** —— 一律 `os.environ.get("XXX", "")`，
   缺了就打一行提示并退出。写死的问题不是「别人看到」，而是它会在推送时炸：

   ```
   2026-12-07 实战：tools/ops/查看监控CI日志.py 第 9 行写死了 GitHub PAT
   → git push 被 GitHub Push Protection 在服务端拦下（GH013: Push cannot contain secrets）
   → 这时**已经 commit 了**，必须 reset --mixed 重写历史才能推
   → 代价远大于一开始就用环境变量
   ```

   同类风险：MySQL 脚本里的 `password=""`、测试里的固定密钥 —— 都要能一眼看出「不是真凭据」。

8. **推不上先看报错来源**，三种情况处理方式完全不同，别一上来就重试：

   | 报错 | 来源 | 怎么办 |
   |---|---|---|
   | `remote: error: GH013 ... Push cannot contain secrets` | GitHub 服务端 secret scanning | 从历史里删掉密钥（reset 重写），换新 token |
   | `Failed to connect` / `Recv failure: Connection was reset` | 网络 | 重试 / 换网络 / 配代理 |
   | `[pre-push] FAILED` | 本地钩子 | 按提示修（文档数字、生成物、测试、ruff） |"""

OLD_TAIL = """6. 密码类配置**只在 `.env` 与 icacls 收紧的本地文件里**，代码里用 `<见 .env>` 占位"""


def main():
    # ---- 开发规范 ----
    t = SPEC.read_text(encoding="utf-8")
    if "GH013" in t:
        print("  - 开发规范已有该条")
    elif OLD_TAIL in t:
        t = t.replace(OLD_TAIL, NEW_RULES, 1)
        SPEC.write_text(t, encoding="utf-8")
        print("  ✅ 开发规范 §六：新增第 7、8 条（硬编码禁令 + 三类报错判别）")
    else:
        print("  ⚠️ 开发规范锚点未匹配")

    # ---- AGENTS.md ----
    a = AGENTS.read_text(encoding="utf-8")
    old = "- `.env` / 密码 / token 永不入库"
    new = ("- `.env` / 密码 / token 永不入库；**脚本里也不许硬编码**，用 `os.environ.get()`\n"
           "  （2026-12-07 写死 PAT 导致 push 被 GitHub 拦过）")
    if "脚本里也不许硬编码" in a:
        print("  - AGENTS.md 已有该条")
    elif old in a:
        AGENTS.write_text(a.replace(old, new, 1), encoding="utf-8")
        print("  ✅ AGENTS.md 第 5 条：补「脚本不许硬编码」")
    else:
        print("  ⚠️ AGENTS.md 锚点未匹配")
    return 0


if __name__ == "__main__":
    sys.exit(main())
