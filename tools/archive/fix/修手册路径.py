# -*- coding: utf-8 -*-
"""修正使用手册里几处与实际情况不符的地方。

修正项：
    1. 重出单镜的命令不存在 → 改成真实可用的三条路径
    2. 配音目录可能为空 → 说明清楚
    3. 视频目录可能是 videos 或 videos_v2
    4. 成片有多个 mp4 → 教怎么认哪个是正式的
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BT = chr(96)

P = Path(r"D:\deepseek文件区\manju\docs\使用手册.md")
t = P.read_text(encoding="utf-8")
fixes = []

# ---------- 1. 任务二：重出某一张图 ----------
old = """## 任务二：某一张图不满意，想重出

**目前的做法：**

1. 去「素材」页找到那一镜
2. 看到它有几版吗？
   - **有 2 版以上** → 可以去「版本」页选另一版
   - **只有 1 版** → 需要重新生成

**重新生成单镜**（命令行，需要一点操作）：

```
python -m manju.cli draw --project 断剑月白 --chapter 1 --shot 12
```"""

new = """## 任务二：某一张图不满意，想换

**按从易到难，三个办法：**

### 办法一：从已有的变体里换（最省事）

1. 「内容 ▾」→「素材」
2. 找到那一镜，看方括号里有没有 `×2`、`×3`
   - **有** → 说明出过好几版，点那一行展开
   - 展开后能看到每一版的文件
3. 挑一版满意的，在「版本」页选中它

### 办法二：自己做好了传上去

1. 自己做一张图，尺寸和原来一样（比如 1080×1920）
2. 「内容 ▾」→「素材」→ 找到那一镜 → 展开
3. 点「上传」，选你的图

**人工上传的图优先级最高**，比 AI 出的高。

### 办法三：让它重出这一镜（要动手删文件）

系统没有「单独重出第 12 镜」的按钮，但有别的路：

1. 把那一镜的图**移到别的文件夹**（别直接删，万一要恢复）
   ```
   projects\\剧名\\chapter_001\\images\\shot_12.png
   → 移到 projects\\剧名\\chapter_001\\images\\_bak\\shot_12.png
   ```
2. 「运维 ▾」→「任务」→ 点「重做出错项」

**系统会检查哪些镜缺图，只补缺的**，已经有的自动跳过。

> 这就是「断点续跑」的用法：删掉哪一镜，它就只重出那一镜。"""

fixes.append((old, new, "任务二"))

# ---------- 2. 第三部分：视频文件位置 ----------
old2 = """**方法二：去文件夹找**

```
manju\\projects\\断剑月白\\chapter_001\\断剑月白_第一章_雪夜.mp4
```"""

new2 = """**方法二：去文件夹找**

```
manju\\projects\\断剑月白\\chapter_001\\
```

打开这个文件夹，会看到**好几个 mp4**，别搞混：

| 文件名 | 是什么 |
|---|---|
| **`断剑月白_第一章_雪夜.mp4`** | 🟢 **要的就是这个**（正式成片，有声音） |
| `断剑月白_无声版.mp4` | 只有画面没声音，中间产物 |
| `_video_only.mp4` | 纯视频拼接，中间产物 |
| `_video_noaudio.mp4` | 同上，中间产物 |

**怎么认**：名字里带「第一章」和集名的那个；或者**文件最大的那个**（示例这个 118.9 MB）。

> 中间产物删了没关系，正式成片别删。"""

fixes.append((old2, new2, "成片位置"))

# ---------- 3. 第七部分：文件都在哪 ----------
old3 = """| 想找什么 | 位置 |
|---|---|
| **做出来的视频** | `projects\\剧名\\chapter_001\\剧名_第一章_xxx.mp4` |
| **每个镜头的图** | `projects\\剧名\\chapter_001\\images\\` |
| **视频片段** | `projects\\剧名\\chapter_001\\videos_v2\\` |
| **配音** | `projects\\剧名\\chapter_001\\audio\\` |
| **每集成本报表** | `projects\\剧名\\chapter_001\\report.xlsx` |
| **素材包** | `projects\\剧名\\chapter_001\\素材包_剧名_第01集\\` |
| **删掉的东西** | `projects\\_trash\\` |
| **配置文件** | `.env`（记事本打开） |
| **记忆（角色/道具）** | `projects\\剧名\\memory.json` |
| **剧本** | `projects\\剧名\\chapter_001\\script.json` |"""

new3 = """| 想找什么 | 位置 | 说明 |
|---|---|---|
| **做出来的视频** | `projects\\剧名\\chapter_001\\*.mp4` | 认名字带「第一章」的，或最大的那个 |
| **每个镜头的图** | `chapter_001\\images\\` 或 `images_v2\\` | 同名镜可能有多个目录（不同批次） |
| **视频片段** | `chapter_001\\videos\\` 或 `videos_v2\\` | 同上，带 `_v2` 的是第二批 |
| **配音** | `chapter_001\\audio\\` | **可能为空**——这一集没生成配音的话就空着 |
| **每集成本报表** | `chapter_001\\report.xlsx` | 双击打开 |
| **素材包** | `chapter_001\\素材包_剧名_第01集\\` | 六个子目录 + 时间轴 |
| **删掉的东西** | `projects\\_trash\\` | 保留 7 天 |
| **配置文件** | `.env` | 记事本打开 |
| **记忆（角色/道具）** | `projects\\剧名\\memory.json` | 角色外貌、道具、世界观 |
| **剧本** | `chapter_001\\script.json` | 分镜表 |

> **为什么有 `images` 和 `images_v2` 两个目录？**
> 换过画风或换过模型之后，新出的图会放在带 `_v2` 的目录里，
> 老的不删。所以同一集可能两批图并存——这也是「风格不统一」的常见原因。"""

fixes.append((old3, new3, "文件位置"))

# ---------- 4. 词表补两条 ----------
old4 = "| **token** | 大模型计费单位，大约 1 个汉字 = 1-2 个 token |"
new4 = """| **token** | 大模型计费单位，大约 1 个汉字 = 1-2 个 token |
| **批次 / v2** | 换画风或换模型后新出的那一批图，和老的并存 |
| **种子 / seed** | 同一串数字出的脸一样，用来固定人物 |"""

fixes.append((old4, new4, "词表"))

n_ok = 0
for old, new, label in fixes:
    if old in t:
        t = t.replace(old, new, 1)
        n_ok += 1
        print("  ✅ %s" % label)
    else:
        print("  ❌ %s 没匹配到" % label)

P.write_text(t, encoding="utf-8")
F = BT * 3
print()
print("手册: %d 字 / %d 行" % (len(t), t.count("\n") + 1))
print("代码块边界: %d（%s）" % (t.count(F),
                               "偶数 OK" if t.count(F) % 2 == 0 else "ODD!"))
bad = [i for i, ch in enumerate(t) if ord(ch) < 32 and ch not in ("\n", "\t")]
print("控制字符: %s" % ("0 OK" if not bad else bad[:3]))
print("修了 %d / %d 处" % (n_ok, len(fixes)))
