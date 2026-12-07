# -*- coding: utf-8 -*-
"""把「前端拆模块后漏了方法名」这条踩坑补进 07 复盘（md + docx）。

背景（2026-12-07）：
    用户点开「内容 → 审核」页，整页报 "Assets.list is not a function"。
    根因：拆 27 个 ES module 时 api.js 的 Assets 只留了 get，漏了 list，
    而 views/audit.js 仍在调用 —— 原生 ES Module 不做跨文件引用检查，
    编译不报错，只有运行时点到那一页才炸。

写入位置：
    07_项目复盘_完整版.md   → 在「## 7.3 前端单文件 222 KB」之后插入 7.3.1
    07_项目复盘_完整版.docx → 同一位置插入段落（python-docx 按段落插入，保持其余排版）
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

MAT = Path(r"D:\deepseek文件区\求职材料")
MD = MAT / "07_项目复盘_完整版.md"
DOCX = MAT / "07_项目复盘_完整版.docx"

BLOCK_MD = """
### 7.3.1 拆完之后漏了一个方法名（2026-12-07）

**现象**：点「内容 → 审核」，整页只显示「页面加载失败：Assets.list is not a function」。

**根因**：拆 27 个 ES module 时，`api.js` 的 `Assets` 只保留了 `get / detail / replace / restore`，
但 `views/audit.js` 仍在调用 `Assets.list(name, chapter)`。
两者其实是同一个端点（`GET /api/assets/{name}/{chapter}` 返回该章节全部镜头素材），
只是 audit 的语义是「列一遍」、assets 页是「取整体」。

**为什么没人发现**：原生 ES Module 不做跨文件引用检查 ——
方法名写错、方法被删掉，**构建不报错**，只有真正点到那个页面、且那个异步分支执行到，才会炸。
这和 TS/打包器能静态检查的情况完全不同。

**修法（两层）**：

```
① 补回 list 别名（指向同一 URL），注释写清为什么保留两个名字
② 加 tests/test_frontend_api_calls.py：
   解析 api.js 的 export const X = { ... } 拿到方法名，
   再扫所有 views 里的 Xxx.method( 调用，未定义即失败
```

**这条测试验证过是有效的**：删掉 `list` → 立刻红
（`audit.js:164 调用了 Assets.list（api.js 里没有）`）；恢复 → 绿。

**顺带全量扫了一遍**：27 个模块 vs 所有调用点，只发现这一处 ——
所以不是「到处都坏」，是「这种错误类型以前没有任何拦截手段」。

**教训（写进开发规范）**：

> 模块化重构的验收标准不是「页面能打开」，而是「**每个页面的每个分支都能走到**」。
> 做不到就把「引用完整性」变成静态检查（这次就是这么补的）。

"""

BLOCK_DOCX = [
    ("7.3.1 拆完之后漏了一个方法名（2026-12-07）", "Heading 2"),
    ("现象：点「内容 → 审核」，整页只显示「页面加载失败：Assets.list is not a function」。", None),
    ("根因：拆 27 个 ES module 时，api.js 的 Assets 只保留了 get / detail / replace / restore，"
     "但 views/audit.js 仍在调用 Assets.list(name, chapter)。两者其实是同一个端点"
     "（GET /api/assets/{name}/{chapter} 返回该章节全部镜头素材），"
     "只是 audit 的语义是「列一遍」、assets 页是「取整体」。", None),
    ("为什么没人发现：原生 ES Module 不做跨文件引用检查 —— 方法名写错、方法被删掉，"
     "构建不报错，只有真正点到那个页面、且那个异步分支执行到，才会炸。"
     "这和 TS/打包器能静态检查的情况完全不同。", None),
    ("修法：① 补回 list 别名（指向同一 URL），注释写清为什么保留两个名字；"
     "② 加 tests/test_frontend_api_calls.py —— 解析 api.js 的 export const X = { ... } 拿到方法名，"
     "再扫所有 views 里的 Xxx.method( 调用，未定义即失败。", None),
    ("这条测试验证过是有效的：删掉 list → 立刻红（audit.js:164 调用了 Assets.list（api.js 里没有））；"
     "恢复 → 绿。", None),
    ("顺带全量扫了一遍：27 个模块 vs 所有调用点，只发现这一处 —— 所以不是「到处都坏」，"
     "是「这种错误类型以前没有任何拦截手段」。", None),
    ("教训（写进开发规范）：模块化重构的验收标准不是「页面能打开」，"
     "而是「每个页面的每个分支都能走到」。做不到就把「引用完整性」变成静态检查（这次就是这么补的）。", None),
]


def patch_md():
    t = MD.read_text(encoding="utf-8")
    if "7.3.1 拆完之后漏了一个方法名" in t:
        print("  - md 已有该节")
        return
    anchor = "## 7.3 前端单文件 222 KB\n\n**没有模块化。改起来慢，而且容易改坏。**\n（后来拆成了 22 个 ES module 共 7,103 行，但旧版单文件仍留在 `static/legacy/` 做兜底。）\n"
    if anchor in t:
        t = t.replace(anchor, anchor + BLOCK_MD, 1)
        MD.write_text(t, encoding="utf-8")
        print("  ✅ 07 md：在 7.3 后插入 7.3.1（%d 行）" % len(t.split("\n")))
    else:
        # 兜底：直接按标题定位插入
        lines = t.split("\n")
        idx = next((i for i, l in enumerate(lines) if l.startswith("## 7.3 前端单文件")), None)
        if idx is None:
            print("  ⚠️ 找不到 7.3 标题")
            return
        lines.insert(idx + 1, BLOCK_MD)
        MD.write_text("\n".join(lines), encoding="utf-8")
        print("  ✅ 07 md：按标题定位插入 7.3.1")


def patch_docx():
    d = Document(str(DOCX))
    paras = d.paragraphs
    for p in paras:
        if "7.3.1 拆完之后漏了一个方法名" in p.text:
            print("  - docx 已有该节")
            return
    target = next((p for p in paras if p.text.strip().startswith("7.3 前端单文件")), None)
    if target is None:
        print("  ⚠️ docx 里找不到 7.3 标题，改为追加到文末")
        for text, style in BLOCK_DOCX:
            np = d.add_paragraph(text)
            if style:
                try:
                    np.style = d.styles[style]
                except KeyError:
                    pass
        d.save(str(DOCX))
        print("  ✅ 07 docx：追加到文末")
        return
    # 在 target 之后依次插入段落（保持顺序：用 insert_paragraph_before 反着插到 target 的下一段前）
    nxt = target._p.getnext()
    from docx.text.paragraph import Paragraph
    anchor_para = Paragraph(nxt, target._parent) if nxt is not None else None
    for text, style in BLOCK_DOCX:
        if anchor_para is not None:
            np = anchor_para.insert_paragraph_before(text)
        else:
            np = d.add_paragraph(text)
        if style:
            try:
                np.style = d.styles[style]
            except KeyError:
                pass
    d.save(str(DOCX))
    print("  ✅ 07 docx：在 7.3 之后插入 7.3.1（%d 段）" % len(BLOCK_DOCX))


def main():
    patch_md()
    patch_docx()
    return 0


if __name__ == "__main__":
    sys.exit(main())
