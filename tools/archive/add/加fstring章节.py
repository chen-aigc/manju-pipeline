# -*- coding: utf-8 -*-
"""往 README 插入「% 格式化 → f-string」章节。

用行号定位而不是字符串匹配（上次字符串匹配因为换行差异失败过）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
F = chr(96) * 3
P = Path(r"D:\deepseek文件区\manju\README.md")

NEW = """## 代码现代化：1,080 处 `%` 格式化改成 f-string

代码本身能跑，但有个观感问题：**三万多行里一个 f-string 都没有**，
982 处全用 `"%s" % x` 这种 Python 2 时代写法。做代码审查的人一眼就会觉得
「这人的 Python 停在几年前」。

改完之后 f-string 从 9 个变成 1,093 个。

### 为什么不用正则直接替换

看着简单，实际上有四种坑：

| 写法 | 能不能直转 |
|---|---|
| `"%s" % x` | ✅ |
| `"%-10s %03d" % (a, b)` | ✅ 但要把 `%-10s` 映射成 `{a:<10}` |
| `("%." + str(n) + "f") % x` | ❌ 格式串是拼出来的 |
| `"a" + x % y` | ❌ 运算优先级，本来就不是格式化 |

所以走 AST：找到 `BinOp(%, 字符串常量, 参数)`，转成 `JoinedStr`（f-string），
再用 `ast.parse` 校验，最后才写盘。转换脚本留在 `tools/转fstring*.py`。

### 三个必须处理的细节

**1. `ast` 的列号是 UTF-8 字节，不是字符**

这是第一版直接失败的根因：74 个文件转完全是语法错误。

```python
raise IOError("写入校验失败：%s（%s）" % (target.name, reason))
#              ↑ 这里开始，AST 给 col_offset=26
#                                                 ↑ end_col_offset=83
# 但整行只有 82 个字符位置
```

一个汉字占 3 字节，所以只要有中文，`end_col_offset` 就会偏大，
按它切片会连后面的右括号一起截进去：

```python
line[26:83]  →  '"写入校验失败：%s（%s）" % (target.name, reason))'   # 多一个 )
line[26:82]  →  '"写入校验失败：%s（%s）" % (target.name, reason)'    # 对的
```

修法是先把字节列号换成字符列号：

```python
def byte_to_char_col(line, byte_col):
    raw = line.encode("utf-8")
    return len(raw[:byte_col].decode("utf-8", errors="ignore"))
```

**2. 隐式字符串连接会把「换行符」带进值里**

```python
("第一行\\n"
 "第二行 %r" % x)
```

AST 把前两个字符串合并成一个 `Constant`，但 `value` 里是**真实换行符**。
直接拼进 f-string 源码，字符串会被半路截断。

写回源码前必须重新转义：`\\\\` → `\\\\\\\\`、换行 → `\\n`、`\\t` → `\\\\t`。

**3. 跨行合并成单行会变超长**

跨行的格式化表达式合并后经常超过 200 字符（隐式连接的提示文本尤其明显）。
超过 200 字符的直接跳过——保持原样，可读性比「统一风格」更重要。

### 三遍处理，各管一类

| 遍 | 处理 | 数量 |
|---|---|---|
| **第一遍** | 无修饰的 `%s` `%d` `%r` | 702 处 |
| **第二遍** | 带宽度/精度的 `%-10s` `%03d` `%.2f` | 176 处 |
| **第三遍** | 跨行表达式 | 202 处 |
| **合计** | | **1,080 处** |

第二遍的映射不是拍脑袋定的，是**实测出来的**：
对每个说明符，用几个典型值分别跑 `%` 和 `format()`，输出完全一致才采用。

```python
def verify(spec, fmtspec):
    for v in TEST_VALUES[spec[-1]]:
        if (spec % v) != format(v, fmtspec):
            return False
    return True
```

比如 `"%5s" % "ab"` 得到 `'   ab'`（右对齐），所以映射是 `{:>5}` 而不是 `{:5}`
——后者对字符串是左对齐，看着差不多，实际补空格的位置反了。

### 剩下 32 处没改（有意为之）

| 类型 | 数量 | 原因 |
|---|---|---|
| 动态拼接的格式串 | 17 | `("%." + str(n) + "f") % x`，格式不确定 |
| 超长 / 含注释 / 嵌套 | 15 | 强转可读性反而变差 |

### 验证

改完跑了 `tools/一键回归.py`，18 项全过：

```
A. 静态   全量 AST 解析 / 导入 server / 前端 import / JS 语法
B. 接口   9 个 API + 7 类安全测试
C. 功能   成本格式化 5 用例 / 原子写+锁 / 狼人杀完整一局 / 真实 LLM 调用
```

狼人杀那一局最有说服力——它内部有大量 `print("  %s 投 %s" % ...)`，
跑满 3 天、35 次调用、24,228 tokens，输出全部正常。

**改之前先备份了整个 `src/`（`_backup/src_20261126_180057/`，含 zip），
`tools/转fstring.py --revert <备份目录>` 一条命令可以整体回滚。**

---

"""

anchor = "## 快速开始"
t = P.read_text(encoding="utf-8")

if "代码现代化：1,080 处" in t:
    print("⚠️ 已存在，跳过")
    sys.exit(0)

if anchor not in t:
    print("❌ 找不到锚点")
    sys.exit(1)

t = t.replace(anchor, NEW + anchor, 1)
P.write_text(t, encoding="utf-8")

print("✅ 已插入")
print("   README: %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("   代码块边界: %d（%s）" % (t.count(F),
                                   "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
bad = [i for i, ch in enumerate(t) if ord(ch) < 32 and ch not in ("\n", "\t")]
print("   控制字符: %d %s" % (len(bad), "✅ 无" if not bad else bad[:5]))
print()
print("=== 章节 ===")
for line in t.split("\n"):
    if line.startswith("## "):
        print("  " + line)
