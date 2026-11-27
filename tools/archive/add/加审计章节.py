# -*- coding: utf-8 -*-
"""往 README 插入「代码审计」章节。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)
F = BT * 3
P = Path(r"D:\deepseek文件区\manju\README.md")

NEW = """## 一轮完整的代码审计：12 个真问题

起因是一次事故（火山账户被测试脚本跑欠费），查完之后干脆把整个项目扫了一遍。
从 3 万行 Python + 6 千行前端里找出 12 个真问题，全部修掉。

### 最严重的三类

**1. 金额单位错 100 倍**

```python
cost_micro = si * 10000      # 1 丝 = 10000 微元？
```

项目里两个金额单位：丝（1 元 = 10,000）和微元（1 元 = 1,000,000）。
所以 1 丝 = **100** 微元，不是 10000。这个 bug 让所有走编排器的账虚高 100 倍：
豆包出图 ¥0.2/张 记成 ¥20/张，一集 40 张从 ¥8 记成 ¥800。

修完后 183 条历史记录也一起除回去了（先备份了数据库）。

**2. 用户身份可以从请求体伪造**

危险操作的审计记录是这么写的：

```python
danger.request(op, params, user=payload.get("user") or "")
```

`payload` 是客户端发来的 JSON。谁都能写 `{"user": "admin"}` 把责任推给别人。
正确来源是 `request.state.user` —— 鉴权中间件写进去的，客户端改不了。

9 处全改掉，加了个 `_current_user(request)` 辅助函数。

**3. 线程共享的调用栈会串台**

```python
class _CallContext:
    stack = []           # 类属性 = 所有线程共享
```

两个线程同时调插件时，A 线程的 `pop()` 会弹掉 B 线程压进去的帧。
改成 `threading.local()` 后每线程一份独立栈。

### 其余九个

| # | 问题 | 后果 |
|---|---|---|
| 4 | `snapshots_restore` 用了不存在的 `chapter` 变量 | 接口一调就 500 |
| 5 | 一段 `retry_failed` 的旧代码粘在了别的函数里 | 死代码，藏未定义变量 |
| 6 | 安全测试真的创建生产任务（40 镜真出图） | **烧了 ¥9.6** |
| 7 | 安全测试用真实数据测「批量删除」 | 确认机制一漏就删数据 |
| 8 | 安全测试开鉴权后不恢复 | 每次回归后页面白屏 |
| 9 | `/static/` 不在鉴权白名单 | 页面白屏（拆前端后引入） |
| 10 | 两个账本口径不同（¥26.85 vs ¥14.12） | 用户不知道该信哪个 |
| 11 | `JsonStore.update(fn)` 返回 None 静默不保存 | 数据悄悄丢 |
| 12 | 配音的 `default_role` 算了没用 | 无角色台词用旁白音色 |

### 几个"看着吓人其实没问题"的

审计的价值不只是"找出问题"，也包括**确认哪些不是问题**：

| 扫描告警 | 结论 |
|---|---|
| `B905 zip 无 strict`（3 处） | 调用前都检查过长度，安全 |
| `B008 默认参数调 Body()`（50 处） | FastAPI 标准写法 |
| `except: pass`（32 处） | 全是清理/日志/通知这类副作用，合理 |
| `RUF012 类属性可变默认`（16 处） | 15 处是只读常量，1 处真问题（已修） |
| `F601 字典重复键`（15 处） | 行为确定（后者覆盖前者），加注释说明，不改 |
| 压测的 160 个 404 | **压测脚本自己的 bug**（二次 URL 编码） |

### 让检查工具能常驻

改完发现一个更大的问题：**这些工具以前没在跑**，所以问题积累下来了。

所以配了 `ruff.toml` 和 `.eslintrc.json`，目标是「零告警」，
这样以后任何时候跑都是干净的，新引入的问题一眼能看见。

```bash
# Python
python -m ruff check src/manju --config ruff.toml
# 结果：All checks passed!

# 前端
npx eslint src/manju/web/static/app/js
# 结果：零告警
```

**配 ignore 的原则**：每条被忽略的规则旁边都写清楚为什么忽略。
比如 `RUF001`（全角字符）是中文项目的必然产物，`B008` 是 FastAPI 的惯用法，
`PLC0415`（函数内 import）是有意的延迟加载 —— 都不是"懒得改"，是"不该改"。

### 最终状态

```
Python 编译    ✅ 117 文件
ruff           ✅ All checks passed
JS 语法        ✅ 22 文件
ESLint         ✅ 零告警
一键回归        ✅ 18/18
熔断单测        ✅ 21/21
并发写测试      ✅ 200/200 零丢失
```

---

"""

anchor = "## 快速开始"
t = P.read_text(encoding="utf-8")

if "一轮完整的代码审计：12 个真问题" in t:
    print("⚠️ 已存在")
    sys.exit(0)

if anchor not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

print("✅ 已插入审计章节")
print("   README: %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
bad = [i for i, ch in enumerate(t) if ord(ch) < 32 and ch not in ("\n", "\t")]
print("   控制字符: %s" % ("0 OK" if not bad else bad[:5]))
print()
print("=== 章节 ===")
for line in t.split("\n"):
    if line.startswith("## "):
        print("  " + line)
