#!/bin/sh
# 推送前检查（由 tools/ops/安装pre-push钩子.py 复制到 .git/hooks/pre-push）
#
# 作用：push 之前自动跑 tools/ops/推送前检查.py，
#       校验文档数字与代码一致、测试通过、仓库没有 .bak/.env 被跟踪。
# 跳过：git push --no-verify
#
# 为什么用相对路径：Git Bash 对含中文的绝对路径容易编码失配，
# 而钩子执行时 cwd 就是仓库根目录，用相对路径最稳。

echo ""
echo "[pre-push] checking docs numbers vs code ..."

PY=".venv/Scripts/python.exe"
if [ ! -f "$PY" ]; then
    PY="python"
fi

"$PY" -X utf8 "tools/ops/推送前检查.py"
RC=$?

if [ $RC -ne 0 ]; then
    echo ""
    echo "[pre-push] FAILED: push blocked."
    echo "[pre-push] fix the issues above, or use: git push --no-verify"
    exit 1
fi

echo "[pre-push] OK"
exit 0
