# -*- coding: utf-8 -*-
"""修工具里对 orchestrator 的旧路径假设（它已经是包了）。

改哪几处：
    tools/ops/推送前检查.py   读 core/orchestrator.py 算行数 → 读包内所有 .py 之和
    tools/ops/核实文档数字.py  打印「实测 orchestrator.py: N 行」→ 包口径
    docs/扩展开发指南.md       「core/orchestrator.py 加一个 _stage_sfx()」
                               → 指到 orchestrator/stages_*.py，并说明 mixin 怎么加
    docs/重构计划.md           「拆前」那张历史表的路径保留（那是历史，不动）

原则：历史记录不动，指导性文档要指到新位置。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\manju")


def fix_pre_push():
    p = R / "tools/ops/推送前检查.py"
    t = p.read_text(encoding="utf-8")
    old = '    orch_lines = len((ROOT / "src/manju/core/orchestrator.py").read_text('
    if old not in t:
        print("  - 推送前检查.py 无需修改")
        return
    # 找到原来的整段（可能两行）
    m = re.search(
        r'    orch_lines = len\(\(ROOT / "src/manju/core/orchestrator\.py"\)\.read_text\(\s*\n?\s*encoding="utf-8"\)\.split\("\\n"\)\)',
        t)
    if not m:
        print("  ⚠️ 推送前检查.py 的 orch_lines 结构变了，需人工看")
        return
    new = ('    # orchestrator 现在是包（2026-12-06 拆的）：按包内所有 .py 行数之和算\n'
           '    _orch_dir = ROOT / "src/manju/core/orchestrator"\n'
           '    orch_lines = sum(len(f.read_text(encoding="utf-8").split("\\n"))\n'
           '                     for f in _orch_dir.glob("*.py"))')
    t = t[:m.start()] + new + t[m.end():]
    p.write_text(t, encoding="utf-8")
    print("  ✅ 推送前检查.py 改为包口径")


def fix_verify_numbers():
    p = R / "tools/ops/核实文档数字.py"
    t = p.read_text(encoding="utf-8")
    if "orchestrator 包" in t:
        print("  - 核实文档数字.py 已改过")
        return
    t = t.replace('print("   实测 orchestrator.py: 1974 行")',
                  'orch_dir = ROOT / "src/manju/core/orchestrator"\n'
                  '    orch_lines = sum(len(f.read_text(encoding="utf-8").split("\\n"))\n'
                  '                     for f in orch_dir.glob("*.py"))\n'
                  '    print("   实测 orchestrator 包: %d 行" % orch_lines)')
    p.write_text(t, encoding="utf-8")
    print("  ✅ 核实文档数字.py 改为包口径")


def fix_guide():
    p = R / "docs/扩展开发指南.md"
    t = p.read_text(encoding="utf-8")
    before = t
    t = t.replace("| 编排层 `core/orchestrator.py` | 串流程、断点恢复、记账 | ❌ 不改 |",
                  "| 编排层 `core/orchestrator/`（包） | 串流程、断点恢复、记账 | ❌ 不改 |")
    t = t.replace("3. `core/orchestrator.py` 加一个 `_stage_sfx()`",
                  "3. `core/orchestrator/stages_media.py` 里加一个 `_stage_sfx()` 方法\n"
                  "   （各阶段是 mixin，加方法即可，`server.py` 不用改）")
    t = t.replace("| 改 `core/orchestrator.py` 适配服务 | 下次换服务又要改 | 把差异收进插件的 `self.config` |",
                  "| 改 `core/orchestrator/` 适配服务 | 下次换服务又要改 | 把差异收进插件的 `self.config` |")
    if t != before:
        p.write_text(t, encoding="utf-8")
        print("  ✅ 扩展开发指南.md 已指向新结构")
    else:
        print("  - 扩展开发指南.md 无需修改")


def main():
    fix_pre_push()
    fix_verify_numbers()
    fix_guide()
    return 0


if __name__ == "__main__":
    sys.exit(main())
