# -*- coding: utf-8 -*-
"""docs/README.md（文档索引）的一致性测试。

为什么需要：
    索引最容易「刚写完很好用，三个月后删了两份文档、加的文档没登记」。
    坏的索引比没有索引更糟 —— 人会照着找，然后找不到。

测试内容：
    1) docs/ 下每个 .md 都在索引里出现
    2) docs/archive/ 下每个文件也在索引里（归档也要能查到）
    3) 索引里的链接没有死链（相对 docs/ 解析）
    4) 两份自动生成的文档在索引里被标注为「自动生成」
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(__file__).resolve().parent.parent
DOC = R / "docs/README.md"


def _text() -> str:
    return DOC.read_text(encoding="utf-8")


def _links(text: str):
    """取出指向仓库内的链接并解析成绝对路径（相对 docs/）。"""
    out = []
    for target in re.findall(r"\]\((?!https?:)([^)#]+)\)", text):
        # 去掉可能出现的 <...> 包裹
        t = target.strip().strip("<>")
        out.append((t, (DOC.parent / t).resolve()))
    return out


class TestDocsIndex:
    def test_index_exists(self):
        assert DOC.exists(), "docs/README.md 不存在"

    def test_all_docs_listed(self):
        """docs/ 下每个 .md（除索引自己）都要在索引里。"""
        text = _text()
        missing = [p.name for p in (R / "docs").glob("*.md")
                   if p.name != "README.md" and p.name not in text]
        assert not missing, "文档索引漏了这些文档：%s" % missing

    def test_archive_listed(self):
        """docs/archive/ 下每个文件也要登记（含 docx）。"""
        text = _text()
        missing = [p.name for p in (R / "docs/archive").iterdir()
                   if p.is_file() and p.name not in text]
        assert not missing, "文档索引漏了这些归档：%s" % missing

    def test_no_dead_paths(self):
        """索引里写的路径必须真实存在（现在只写路径、不做跳转链接）。"""
        text = _text()
        # 取出反引号里的仓库路径：`docs/xxx.md`、`安装教程.md` …
        paths = re.findall(r"`([^`]+?\.(?:md|docx|png|gif))`", text)
        dead = [x for x in set(paths) if not (R / x).exists()]
        assert not dead[:10], "文档索引里有不存在的路径：%s" % dead[:10]

    def test_generated_docs_marked(self):
        """两份自动生成的文档必须被标明，否则有人会去手改。"""
        text = _text()
        for name in ("文件说明.md", "脚本使用说明.md"):
            assert name in text
        assert "自动生成" in text, "索引里要说明哪两份是自动生成的"

    def test_quick_start_section_exists(self):
        """索引必须给「你是哪种人」的入口 —— 这是它存在的意义。"""
        text = _text()
        assert "30 秒" in text or "你是哪种人" in text
        assert "按「我想干什么」找" in text or "我想…" in text
