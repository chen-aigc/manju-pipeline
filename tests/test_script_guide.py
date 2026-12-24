# -*- coding: utf-8 -*-
"""docs/脚本使用说明.md 的一致性测试。

为什么需要：
    这份文档回答「这个脚本能不能跑」。它漏了某个脚本，别人就不知道
    新增的脚本是只读还是会改数据 —— 这比没有文档更危险。

测试内容：
    1) tools/ops 下每个 .py 都出现在文档里
    2) tools/tests 下每个 .py 都出现在文档里
    3) tools/launch 下每个 .bat 都出现在文档里
    4) 危险类脚本必须被明确标成「危险」（不许混进只读组）
    5) 文档里的链接没有死链（链接相对 docs/ 解析）
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(__file__).resolve().parent.parent
DOC = R / "docs/脚本使用说明.md"


def _guide() -> str:
    return DOC.read_text(encoding="utf-8")


def _links(text: str):
    """取出指向仓库内的链接，并解析成绝对路径（相对 docs/）。"""
    out = []
    for target in re.findall(r"\]\((?!https?:)([^)#]+)\)", text):
        out.append((target, (DOC.parent / target).resolve()))
    return out


class TestScriptGuideCoverage:
    def test_guide_exists(self):
        assert DOC.exists(), "docs/脚本使用说明.md 不存在（跑 tools/ops/生成脚本说明.py）"

    def test_ops_scripts_listed(self):
        text = _guide()
        missing = [p.name for p in (R / "tools/ops").glob("*.py")
                   if p.name not in text]
        assert not missing[:10], (
            "脚本说明漏了这些 ops 脚本（重新跑 生成脚本说明.py）：%s" % missing[:10])

    def test_experiment_scripts_listed(self):
        text = _guide()
        missing = [p.name for p in (R / "tools/tests").glob("*.py")
                   if p.name not in text]
        assert not missing[:10], (
            "脚本说明漏了这些实验脚本：%s" % missing[:10])

    def test_launch_scripts_listed(self):
        text = _guide()
        missing = [p.name for p in (R / "tools/launch").glob("*.bat")
                   if p.name not in text]
        assert not missing, "脚本说明漏了这些启动脚本：%s" % missing

    def test_dangerous_scripts_are_marked(self):
        """会改系统状态的脚本必须落在「危险」一节里。

        检查方式：把文档按 `## ` 切段，找出标题含「危险」的那段，
        确认这些脚本名出现在该段内。
        """
        text = _guide()
        sections = re.split(r"\n## ", text)
        danger = next((s for s in sections if s.startswith("五、危险")), "")
        assert danger, "文档里找不到「危险」一节"
        must_be_danger = [
            "MySQL安全加固.py", "安装便携MySQL.py", "清理多余mysqld进程.py",
            "MySQL设密码走共享内存.py",
        ]
        missing = [n for n in must_be_danger if n not in danger]
        assert not missing, "这些脚本必须在「危险」一节：%s" % missing

    def test_no_dead_paths(self):
        """脚本说明里写的路径必须存在。"""
        text = _guide()
        # 表格行形如：| `tools/ops/xxx.py` | ... |
        paths = re.findall(r"^\| `([^`]+)`", text, re.M)
        dead = [x for x in set(paths) if not (R / x).exists()]
        assert not dead[:10], "脚本说明里有不存在的路径：%s" % dead[:10]
