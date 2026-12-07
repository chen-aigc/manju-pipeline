# -*- coding: utf-8 -*-
"""把 `manju fix`（人工待办闭环）写进文档，并更新重构需求清单的状态。

涉及：
    docs/管线生成流程.md   新增「人工待办闭环」小节（放在故障对照表前）
    docs/重构需求清单.md   `manual` 那行从 ⬜ 改成 ✅（导出/导入已实现）
    docs/使用手册.md       命令速查表补一行（如果有该表）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")

FLOW_SECTION = """## 七、人工待办闭环：`manju fix`

**为什么需要**：管线跑完总会留下「机器判不了、必须人看一眼」的东西 ——
单镜崩坏、视频没生成降级、文件损坏。这些记在 `manual_todo/todos.json`（管线自动写）
和 `manual_todo/bad_shots.json`（人工审核标废），但之前只有 Web 界面能看。

```bash
# ① 导出（生成一张给人填的表格）
python -m manju.cli fix 断剑月白 --chapter 1
#   → chapter_001/manual_todo/待人工清单.xlsx（带「怎么填」说明页）
#   → chapter_001/manual_todo/待人工清单.json（给程序读）

# ② 人工填「动作」列：重跑 / 人工补 / 跳过
#    人工补的素材放 manual/images/shot_003.png（或 videos/audio 同名目录）

# ③ 导回（应用决定）
python -m manju.cli fix 断剑月白 --chapter 1 --import
python -m manju.cli fix 断剑月白 --chapter 1 --import --dry-run   # 只演练不写入

# ④ 只重跑被标记的镜
python -m manju.cli run 断剑月白 --chapter 1 --stages image,video,edit
```

**三个动作的语义**（写进代码了，表格里选错会提示）：

| 动作 | 效果 |
|---|---|
| 重跑 | 标记进 `bad_shots.json` → 下次只重跑这些镜（不是整集重跑，省几十块） |
| 人工补 | 检查 `manual/` 下有没有对应素材；有就取消自动标记，管线优先用人工素材 |
| 跳过 | 确认没问题 → 取消标记 |

**设计约束**：只认这三个值，表格里写别的会被忽略并提示；
`todos.json` 由管线自动维护，人工的标记一律写 `bad_shots.json`（两个写者不打架、重跑不冲掉）。

---

"""


def main():
    flow = ROOT / "docs" / "管线生成流程.md"
    t = flow.read_text(encoding="utf-8")
    if "## 七、人工待办闭环" in t:
        print("  - 管线生成流程 已有该节")
    else:
        anchor = "## 七、常见故障对照"
        if anchor not in t:
            print("  ⚠️ 找不到「常见故障对照」锚点")
        else:
            t = t.replace(anchor, FLOW_SECTION + anchor.replace("## 七、", "## 八、"), 1)
            # 后面的八/九顺延
            t = t.replace("## 八、想扩展的时候改哪里", "## 九、想扩展的时候改哪里", 1)
            flow.write_text(t, encoding="utf-8")
            print("  ✅ 管线生成流程：新增「七、人工待办闭环」，原七/八顺延")

    # 重构需求清单：manual 那行
    req = ROOT / "docs" / "重构需求清单.md"
    rt = req.read_text(encoding="utf-8")
    old = "| `manual` | ⬜ 新增 | **导出待做清单 → 人工补 → 导入** |"
    new = "| `manual` | ✅ 已做 | **导出待做清单 → 人工补 → 导入**（`manju fix`，2026-12-08） |"
    if old in rt:
        req.write_text(rt.replace(old, new, 1), encoding="utf-8")
        print("  ✅ 重构需求清单：manual 标为已做")
    elif "manju fix" in rt:
        print("  - 重构需求清单 已更新")
    else:
        print("  ⚠️ 重构需求清单里没找到 manual 那行")

    # 使用手册命令速查（若有表格）
    use = ROOT / "docs" / "使用手册.md"
    ut = use.read_text(encoding="utf-8")
    if "manju.cli fix" in ut:
        print("  - 使用手册 已有 fix 说明")
    elif "`python -m manju.cli audit" in ut:
        old2 = "`python -m manju.cli audit"
        idx = ut.find(old2)
        line_start = ut.rfind("\n", 0, idx) + 1
        line_end = ut.find("\n", idx)
        line = ut[line_start:line_end]
        add = line + "\n" + line.replace("audit", "fix").replace("整集一致性审核（批内找异类）",
                                                               "导出/导回人工待办清单")
        use.write_text(ut[:line_start] + add + ut[line_end:], encoding="utf-8")
        print("  ✅ 使用手册：命令表补 manju fix")
    else:
        print("  - 使用手册没有明显的命令表，跳过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
