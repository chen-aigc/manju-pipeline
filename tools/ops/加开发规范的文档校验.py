# -*- coding: utf-8 -*-
"""给 docs/开发规范.md 加数字校验（跟 README / 架构设计 一样被测试盯着）。

为什么：
    这份规范里写了「现有 11 个 routers 模块」「139 个操作」这类数字，
    和别处一样会过期。既然仓库的规矩是「文档数字由测试兜底」，
    新文档也要守同一条规矩，否则半年后它就成了最不可信的那份文档。

校验项：
    · routers/ 模块数 == 规范里写的数字
    · openapi 操作数 == 规范里写的数字
    · 规范里提到的检查脚本都真实存在
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\manju\tests\test_docs_consistency.py")

BLOCK = '''

class TestDevGuideNumbers:
    """docs/开发规范.md 里的数字也得对得上代码（新增规范时立的规矩）。"""

    def _guide(self) -> str:
        return _read(ROOT / "docs" / "开发规范.md")

    def test_router_module_count(self):
        """规范里说 routers 有 N 个模块 —— 与磁盘上实际数量一致。"""
        t = self._guide()
        m = re.search(r"现有\\s*(\\d+)\\s*个", t)
        assert m, "开发规范里没找到「现有 N 个 routers 模块」的说法"
        claimed = int(m.group(1))
        actual = len([p for p in (ROOT / "src/manju/web/routers").glob("*.py")
                      if p.name != "__init__.py"])
        assert claimed == actual, (
            "开发规范说 %d 个 routers 模块，实际 %d 个" % (claimed, actual))

    def test_operation_count(self):
        """规范里写的操作数要与 openapi 一致。"""
        t = self._guide()
        m = re.search(r"(\\d+)\\s*个(?:操作|接口)", t)
        if not m:
            return  # 没写就不校验
        claimed = int(m.group(1))
        _paths, ops = _openapi_counts()
        assert claimed == ops, (
            "开发规范说 %d 个操作，openapi 实际 %d 个" % (claimed, ops))

    def test_mentioned_tools_exist(self):
        """规范里点名引用的脚本必须真实存在（别写了工具名却没有文件）。"""
        t = self._guide()
        mentioned = set(re.findall(r"tools/(?:ops/)?[\\w\\u4e00-\\u9fa5]+\\.py", t))
        missing = [x for x in mentioned if not (ROOT / x).exists()]
        assert not missing, "开发规范提到的脚本不存在：%s" % missing
'''

if __name__ == "__main__":
    t = TEST.read_text(encoding="utf-8")
    if "TestDevGuideNumbers" in t:
        print("  已加过")
        sys.exit(0)
    if "import re" not in t:
        t = t.replace("import sys", "import re\nimport sys", 1)
    TEST.write_text(t.rstrip() + "\n" + BLOCK, encoding="utf-8")
    print("  ✅ test_docs_consistency.py 加 TestDevGuideNumbers（3 个用例）")
