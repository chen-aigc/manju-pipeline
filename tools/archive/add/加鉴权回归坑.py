# -*- coding: utf-8 -*-
"""往 README 的前端章节里补「鉴权白名单回归」这个坑。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)
F = BT * 3

P = Path(r"D:\deepseek文件区\manju\README.md")
t = P.read_text(encoding="utf-8")

# 在前端章节的「四个坑」里补第 5 个
OLD = """### 顺带修的老问题"""

NEW = """**5. 拆文件之后忘了鉴权白名单（最阴的一个）**

这个坑是上线之后才炸的，现象是「页面只剩一个标题，看起来前端崩了」。

链路是这样：

```
前端从 1 个文件拆成 27 个
    ↓
CSS / JS 全在 /static/app/ 下面
    ↓
鉴权中间件只放行了 "/" 和几个 /api/ 路径
    ↓
鉴权一开 → /static/ 全部 401
    ↓
浏览器拿不到 CSS 和 JS → 页面白屏
```

**单文件时代没这个问题**——CSS 和 JS 都内联在 `index.html` 里，
而 `index.html` 在放行名单里，所以拆之前怎么测都没事。

拆之后，`/static/` 成了新的必经路径，而它不在白名单。
这类问题叫「横切关注点的回归」：改架构的时候，注意力都在模块划分上，
很容易忘掉鉴权、日志、限流这些「横在中间」的东西。

修法：

```python
AUTH_WHITELIST_PREFIX = (
    "/static/",   # CSS / JS
    "/media/",    # 图片（<img> 发请求带不了 Authorization 头）
    "/thumb/",    # 缩略图
)
```

**更难查的是：为什么鉴权会突然被打开？**

答案是安全测试脚本。它为了测越权会把鉴权打开，但跑完不关——
于是每跑一次回归，系统的鉴权状态就被改成「开启」。
而 `enabled` 是持久化在 `_users.json` 里的，所以会一直留着。

修的时候还撞到第二层：

```
finally 里想重新登录再关鉴权
    ↓
登录返回 429（安全测试自己把登录接口打到限流了）
    ↓
拿不到 token → 401 → 关不掉
```

**最终修法：HTTP 关闭失败时直接改配置文件。**
`AuthManager.enabled()` 每次都重新读文件，所以改文件立即生效，
不依赖接口、也不怕限流。

这个坑的教训是：**测试脚本不应该留下副作用**。
它会改系统状态（开鉴权），就必须负责改回去，
而且「改回去」这个动作本身要能扛住它自己造成的副作用（限流）。

### 顺带修的老问题"""

if OLD not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

if "拆文件之后忘了鉴权白名单" in t:
    print("⚠️ 已存在")
    sys.exit(0)

t = t.replace(OLD, NEW, 1)
P.write_text(t, encoding="utf-8")

print("✅ 已补进 README")
print("   README: %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
bad = [i for i, ch in enumerate(t) if ord(ch) < 32 and ch not in ("\n", "\t")]
print("   控制字符: %s" % ("0 OK" if not bad else bad[:5]))
