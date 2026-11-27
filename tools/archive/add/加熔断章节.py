# -*- coding: utf-8 -*-
"""往 README 插入「熔断与安全防护」章节。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)
F = BT * 3
P = Path(r"D:\deepseek文件区\manju\README.md")

NEW = """## 熔断：别让一次事故烧掉整个账户

2026-11-26 真实发生了一次：火山账户余额耗尽后，任务没有停下来，
继续对剩下的镜头一个个发起请求，47 次失败全部白跑。
如果我用的接口是「失败也计费」的类型，损失就不止这些。

当时的机制里只有「事后记账」：

| 有 | 缺 |
|---|---|
| 每次调用记一条账 | 事中止损 |
| 预算告警 `COST_ALERT` | 超了只提示，不拦截 |
| `probe` 能查服务可用性 | 跑任务前不自动调 |

补了三层防护，分别管「事中」「事前」和「测试期」。

### 一、熔断：连续失败就停（事中）

`core/circuit.py` 里的 `CircuitBreaker`，接在出图和视频两个阶段里。

规则只有两条，都是围绕「别继续扔钱」：

```
连续失败 N 次  →  中止当前阶段（默认 5）
单阶段花费超限  →  中止当前阶段（默认 0 = 不限）
成功一次       →  连续失败计数清零
```

**为什么要「连续」而不是「累计」**：单个镜头偶发失败是正常的（模型抖动、
网络抖动），累计会误伤；但连着 5 次失败几乎只可能是账号欠费、密钥失效
或服务挂了 —— 这时候继续跑就是纯浪费。

**为什么成功要清零**：40 个镜头里坏 2 个是正常的，不能因为总量到 5 就停。
必须是「接连不断」才算异常。

熔断抛出的是 `CircuitOpen`，这个异常在 `run()` 里**故意不吞**：

```python
except CircuitOpen as exc:
    self.state.data["stage"] = "circuit_open"
    raise          # 不吞掉，吞掉会继续跑后面的阶段
```

然后在 `jobs._execute` 里捕获它，**中止整个任务而不是跳过这一集**：

```python
if isinstance(exc, CircuitOpen):
    job.error = str(exc)
    job.status = "failed"
    break          # 不跑下一集了
```

**这一点很关键**：如果只中止当前集、继续跑下一集，那下一集会重新
从第 1 镜开始失败 5 次，然后再次中止 —— 依然是浪费。

### 二、日限额：超了不让提交（事前）

`DAILY_COST_LIMIT_YUAN`（默认 0 = 不限），在 `POST /api/jobs` 里检查：

```python
if today_cost >= DAILY_COST_LIMIT_YUAN:
    raise HTTPException(429, "今日已花费 ¥9.89，超过日限额 ¥5.00")
```

检查放在 `manager.submit()` **之前**，所以被拦下的请求连任务都不会创建。

那次事故里如果有这个检查，后面的几个任务根本不会启动。

### 三、测试脚本不许留下副作用（测试期）

同一天还发现了更隐蔽的问题：**安全测试脚本会真的创建生产任务**。

```python
# 测「operator 能不能提交任务」时
st_o, _ = http("POST", "/api/jobs", {"project": "X", "chapter": 1}, tok_op)
```

operator 有权限 → 任务真的被创建 → `target_shots` 没传，服务端默认 40 →
**真的去出了 40 张图**。跑了 6 次安全测试，就有 6 个任务在烧钱。

修法是双保险：

```python
def submit_and_cancel(payload, token):
    p = dict(payload)
    p.setdefault("target_shots", 1)   # 最多 1 张图，不是 40
    st, body = http("POST", "/api/jobs", p, token)
    if st == 200:
        http("POST", "/api/jobs/%s/cancel" % json.loads(body)["id"])
    return st, body
```

**两个都要**：光加 `target_shots` 任务还是会跑；光取消有可能在取消生效前
就已经出了一张图。

同类问题还有一处：危险操作的测试用真实数据试探 ——
「批量删除」直接对 `断剑月白` 第 1 集发 `{"op": "delete", "shots": [1]}`。
虽然确认机制把它拦住了（403），但一旦哪天确认机制有 bug，测试本身就成了
删数据的工具。现在改成 `shots: [9999]`（不存在的镜头），路径保持真实
（才能测出确认机制），但即使绕过也删不到东西。

### 配置

```bash
# 连续失败几次触发熔断，0 = 关闭
CIRCUIT_MAX_FAILS=5

# 单阶段花费上限（元），0 = 不限
CIRCUIT_MAX_COST_YUAN=0

# 当日累计花费上限（元），0 = 不限
DAILY_COST_LIMIT_YUAN=0
```

**建议**：跑真任务时把 `DAILY_COST_LIMIT_YUAN` 设成一个你能接受的数，
比如一集的预算 × 2。它不会影响正常使用，但能兜住"手滑连点五次"这种事故。

### 验证

| 测试 | 结果 |
|---|---|
| 熔断器单元测试（`tools/测熔断器.py`） | 21 项全过：连续失败、成功清零、花费超限、阈值 0 关闭 |
| 熔断集成测试（`tools/测熔断集成.py`） | 假插件连失败 3 次后中止，provider 只被调用 3 次（不是 5 次） |
| 日限额 | 今日 ¥9.89 > 限 ¥5 → HTTP 429，任务未创建 |

---

"""

anchor = "## 快速开始"
t = P.read_text(encoding="utf-8")

if "熔断：别让一次事故烧掉整个账户" in t:
    print("⚠️ 已存在")
    sys.exit(0)

if anchor not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

print("✅ 已插入熔断章节")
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
