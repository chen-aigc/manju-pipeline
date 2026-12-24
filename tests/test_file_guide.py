# -*- coding: utf-8 -*-
"""给 docs/文件说明.md 加一致性测试：文档必须跟得上文件系统。

为什么需要（这份文档最怕的就是「看起来全、其实漏了」）：
    它是自动生成的，但生成脚本不会自己跑。
    如果有人新增了一个模块却忘了重新生成，文档里就没有它 ——
    而「文件说明」缺文件这件事，比没有文档更容易误导人。

测试内容：
    1) src/manju 下每个 .py 都在文档里出现过（按相对路径）
    2) tools 下每个脚本都在文档里（archive 按子目录汇总，不要求逐文件）
    3) docs 下每个 .md 都在文档里
    4) 文档里链接的路径都真实存在（防止删文件后留下死链）
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(__file__).resolve().parent.parent
DOC = R / "docs/文件说明.md"


def _guide() -> str:
    return DOC.read_text(encoding="utf-8")


def _listed_paths(text: str):
    """取出指向仓库内文件的链接目标，并按「相对 docs/」解析成绝对路径。

    为什么不能直接用于存在性判断：
        文档在 docs/ 下，链接写成 ../tools/foo.py；
        直接拿 "../tools/foo.py" 去仓库根找会判成死链。
    """
    return {(DOC.parent / t).resolve()
            for t in re.findall(r"\]\((?!https?:)([^)#]+)\)", text)}


class TestFileGuideCoverage:
    def test_guide_exists(self):
        assert DOC.exists(), "docs/文件说明.md 不存在（跑 tools/ops/生成文件说明.py）"

    def test_src_files_all_listed(self):
        """src/manju 下每个 .py 都要在文档里。"""
        text = _guide()
        missing = []
        for p in (R / "src/manju").rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            rel = p.relative_to(R).as_posix()
            if rel not in text:
                missing.append(rel)
        assert not missing[:10], (
            "文件说明漏了这些源码文件（重新跑 生成文件说明.py）：%s" % missing[:10])

    def test_tools_scripts_listed(self):
        """tools 下每个脚本都要在文档里（archive 只要求出现子目录）。"""
        text = _guide()
        missing = []
        for p in (R / "tools").rglob("*"):
            if not p.is_file() or p.suffix not in (".py", ".bat", ".ps1", ".sh"):
                continue
            if "__pycache__" in p.parts:
                continue
            rel = p.relative_to(R).as_posix()
            if "tools/archive/" in rel:
                continue        # archive 按子目录汇总，不逐文件列
            if rel not in text:
                missing.append(rel)
        assert not missing[:10], (
            "文件说明漏了这些工具（重新跑 生成文件说明.py）：%s" % missing[:10])

    def test_docs_all_listed(self):
        text = _guide()
        missing = []
        for p in (R / "docs").glob("*.md"):
            rel = p.relative_to(R).as_posix()
            if rel == "docs/文件说明.md":
                continue
            if rel not in text:
                missing.append(rel)
        assert not missing, "文件说明漏了这些文档：%s" % missing

    def test_no_dead_paths(self):
        """文档里写的路径必须存在（删了文件要重新生成）。"""
        text = _guide()
        # 表格行形如：| `src/manju/cli.py` | 547 | ... |
        paths = re.findall(r"^\| `([^`]+)`", text, re.M)

        def _exists(x: str) -> bool:
            # archive 那段是按子目录汇总的，写的是 `add` / `fix` 这种目录名，
            # 真实位置在 tools/archive/<name> 下
            return (R / x).exists() or (R / "tools/archive" / x).exists()

        dead = [x for x in set(paths) if not _exists(x)]
        assert not dead[:10], "文件说明里有不存在的路径：%s" % dead[:10]
