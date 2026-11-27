# -*- coding: utf-8 -*-
"""往 README 插入「并发与限流」章节。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)
F = BT * 3
P = Path(r"D:\deepseek文件区\manju\README.md")

NEW = """## 并发与限流：压测出来的两个数

### 并发写：200 次零丢失

这个项目历史上出过一次真事故：CLI 和 Web 同时改配置，后写覆盖先写，
4 进程各写 25 次只留了 22 —— **78% 丢失**。

修法是 `core/store.py` 的跨进程同步层（文件锁 + mtime 变更检测 + 原子读改写）。
压测验证：

```
8 线程 × 25 次「读-改-写」= 200 次
最终 n = 200（期望 200）      ✅ 零丢失
```

HTTP 层也一样：并发提交 5 个任务，`_jobs.json` 里 5 个全在。

### 但踩了个 API 设计的坑

测并发写的时候写出过这个：

```python
store.update(lambda d: d.__setitem__("n", d.get("n", 0) + 1))
```

跑完 200 次，最终 `n = 1` —— 看起来像「丢失率 99.5%」的灾难级 bug。

查了半天才发现是 API 用法问题：`update(fn)` 原来的约定是
**「fn 返回 None 表示不保存」**，而 `__setitem__` 恰好返回 None。
于是 200 次调用全都「静默不保存」，但 `update` 依然返回 `(True, data)`，
调用方以为成功了。

**这类「静默失败」是最难查的一类 bug**——它不报错、不崩溃，只是数据没进去。

修法：把约定改成必须返回 data，返回 None 直接抛 `TypeError`：

```python
if result is None:
    raise TypeError(
        "JsonStore.update(fn) 的 fn 必须返回 data。\\n"
        "  正确: def fn(d): d['k'] = v; return d\\n"
        "  错误: store.update(lambda d: d.__setitem__('k', v))"
    )
```

想表达「这次不用保存」就在 fn 里抛异常，调用方会收到 `(False, exc)`，
语义明确。

### 限流：从 10 QPS 放宽到 20 QPS

压测发现 600 次/分（10 QPS）会误伤正常使用：

```
540 个请求 / 8 秒 = 65 req/s
→ 触发限流，之后所有接口 429，要等 48 秒
```

**新版前端一个页面就要发 8~10 个请求**（总览页 8 个接口），加上任务页和监控页
都有轮询（3 秒一次），再加上多人同时用 —— 10 QPS 确实不够。

放宽到 **1200 次/分（20 QPS）**：

| 接口 | 之前 | 现在 |
|---|---|---|
| 普通接口 | 600/min | **1200/min** |
| 健康检查 | 600/min | **1200/min** |
| 登录 | 10/min | **10/min**（不变，防爆破） |

配置项在 `config.py`：`HTTP_RATE_API` / `HTTP_RATE_HEALTH` / `HTTP_RATE_LOGIN`。

修复后同样的压测：**700 个请求全 200，零 429，零 5xx**。

### 压测还顺带确认了另外三件事

| 担心 | 实测结果 |
|---|---|
| **插件注册表 `_REGISTRY` 无锁** | 无 `RuntimeError` —— `import_module` 幂等，`force=True` 不会重建 |
| **`plugins/monitor` 的 `_wrapped` 有 check-then-act 竞态** | 无异常 —— 包装幂等，重复无害 |
| **16 个接口并发读同一批 JSON** | 无 `JSONDecodeError` —— 原子写 + mtime 检测有效 |

### 压测脚本自己也有个坑

第一版压测报了 160 个 404，查了半天发现是脚本自己的 bug：
路径里的中文已经 `quote` 过，`call()` 里又 `quote` 了一次，
`%E6` 变成 `%25E6` → 404。

**8 个带中文的路径 × 20 次 = 160，正好对上。**

教训：**压测脚本本身也要先验证**，不然花时间追一个不存在的服务端 bug。

---

"""

anchor = "## 快速开始"
t = P.read_text(encoding="utf-8")

if "并发与限流：压测出来的两个数" in t:
    print("⚠️ 已存在")
    sys.exit(0)

if anchor not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

print("✅ 已插入并发章节")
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
