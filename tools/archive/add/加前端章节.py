# -*- coding: utf-8 -*-
"""往 README 里插入「前端重构」章节。

上一轮用正则改 README 出过事故（误伤 168 处），这次用精确锚点替换，
改完立刻校验章节结构和代码块配对。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\README.md")

NEW = """## 前端：从 222 KB 单文件拆成 27 个模块

原来的前端是一个 `index.html`，里面塞了 HTML、CSS、JS 三样东西，
222 KB、4,623 行、131 个全局函数。一个人用勉强够，交接就是灾难。

现在拆成 27 个文件、18 个页面，仍然是原生 ES module，**没有构建步骤**——
改完刷新就生效，部署还是拷贝静态文件。

### 结构

```
static/app/
├── index.html          骨架（0.9 KB）
├── css/                4 个文件（16 KB）
└── js/
    ├── api.js          30 个接口封装（一处改，处处生效）
    ├── utils.js        8 个工具（el / table / esc / toast …）
    ├── router.js       hash 路由 + 分组折叠导航
    └── views/          18 个页面，一个文件一页
```

| 项 | 旧 | 新 |
|---|---|---|
| 入口文件 | 222 KB | **0.9 KB** |
| 全局函数 | 131 个 | **0** |
| 裸 `fetch` | 55 处 | **0**（全走 `api.js`） |
| XSS 防护 | 无 | **有**（`esc()`） |
| 轮询清理 | 切页不停 | **切页自动停** |

### 拆的过程中撞到的四个坑

**1. 加 no-store，否则改了没变化**

ES module 按 URL 缓存，模块之间靠 import 引用、URL 上没版本号。
改完 `router.js` 刷新页面还是老行为，排查半天才发现是缓存。

现在服务端给 `/static/app/` 一律加 `Cache-Control: no-store`。
这个坑值得写出来——它让「改了没生效」的排查成本变得非常高。

**2. CSS 拆完基础规则要放最前**

第一版把 `:root`、`*` 归到了 components.css，结果变量在使用它的文件之后才定义。
分层顺序必须是：base → layout → components → responsive。

**3. 横向滚动会把整个页面撑破**

分镜改成横向排列后，里层有 5000px 宽的内容。`.panel` 没有 `min-width: 0`
就被撑宽，进而把 `.flex2` 和 `.wrap` 一起撑破，左边视频被裁掉半边。

修法是每一层 flex item 都补 `min-width: 0`——少一层就溢。

**4. 变量名遮蔽函数**

`render()` 里写了个 `const bar = el('div', ...)`，而模块级有个
`function bar(pct)` 画进度条。局部变量把函数遮蔽了，报 `bar is not a function`。
改名 `barPanel` / `progressBar` 解决。

### 顺带修的老问题

| 问题 | 现象 | 原因 |
|---|---|---|
| **表格只显示 2 列** | 6 列的表格只看到前 2 列 | `.scroll-box` 有 overflow 但表格没设 `min-width: max-content`，后面被裁掉且无滚动条 |
| **成片页一直显示「未成片」** | 明明有 118 MB 的 mp4 | 后端只认 `chapter_001.mp4`，实际文件叫 `断剑月白_第一章_雪夜.mp4` |
| **分镜点开 404** | shot_28 打不开 | 图片路径写死 `images_v2`，而该镜只在 `images` 里 |

第三个改成页内弹窗（不跳新标签），并做了两级路径回退。

### 滚动区的「悬停接管、移出即停」

分镜横向、事件表纵向，两处都需要「鼠标停在上面才滚动，移出立即停」。

默认的滚动链（scroll chaining）在不同浏览器、不同嵌套层下表现不一致，
经常出现两种坏体验：鼠标只是路过页面就被卡住；或者元素明明还能滚，
滚轮却先把页面滚走了。

现在的做法是显式接管：`overscroll-behavior: contain` 阻止滚动链，
`wheel` 里判断是否到边界，`mouseleave` 里重设 scroll 位置打断平滑滚动。

---

"""

anchor = "## 快速开始"
if anchor not in P.read_text(encoding="utf-8"):
    print("❌ 找不到锚点")
    sys.exit(1)

t = P.read_text(encoding="utf-8")
if "前端：从 222 KB 单文件" in t:
    print("⚠️ 已存在，跳过")
    sys.exit(0)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

# 校验
F = chr(96) * 3
print("✅ 已插入")
print("   README: %d 字" % len(t))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 ✅" if t.count(F) % 2 == 0 else "❌"))
print()
print("=== 章节 ===")
for line in t.split("\n"):
    if line.startswith("## "):
        print("  " + line)
