# -*- coding: utf-8 -*-
"""给后端核心公共函数补 docstring。

挑的是「被多处调用、又没写说明」的：
    core/integrity.py    validate_video / validate_audio
    core/atomic.py       atomic_write_text / atomic_copy
    core/simhash.py      is_duplicate
    plugins/registry.py  get_class
    image_gen.py         set_input / queue_prompt
    config.py            env
    core/face_memory.py  cosine
    core/visual_memory.py cosine
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path(r"D:\deepseek文件区\manju\src\manju")

# (文件, 函数名, docstring)
DOCS = [
    ("core/integrity.py", "validate_video",
     """校验视频文件是否可用（能读到流、时长 > 0、体积达标）。

    Args:
        path: 视频路径
        deep: True 时完整解码一遍（慢，但能抓出中间损坏）

    Returns:
        (ok, 失败原因)。ok 为 True 时原因是空字符串。
    """),

    ("core/atomic.py", "atomic_write_text",
     """原子写文本：先写临时文件再 rename，中途崩不会留半截文件。

    Args:
        target: 目标路径
        text:   内容
        encoding: 编码
        verify: 可选校验函数 f(path) -> (ok, reason)，rename 前调用

    Returns:
        True 成功；False 失败（原文件未动）。
    """),

    ("core/simhash.py", "is_duplicate",
     """两个 SimHash 指纹是不是「几乎一样」。

    Args:
        a:      指纹 1（int）
        b:      指纹 2（int）
        threshold: 允许不同的位数，默认 3（越小越严格）

    Returns:
        True 表示判为重复。
    """),

    ("plugins/registry.py", "get_class",
     """按类别 + 名字取插件类。

    Args:
        kind: 插件类别（script / image / video / tts / bgm / edit / log ...）
        name: 实现名（doubao / jimeng / ark ...）

    Returns:
        插件类（还没实例化）。

    Raises:
        KeyError: 没注册过，错误信息里会列出这个类别下的可用实现。
    """),

    ("image_gen.py", "set_input",
     """改 ComfyUI workflow 里某个节点的输入值。

    workflow 是一层套一层的 dict，按 (节点 id, key) 定位到具体参数。
    典型用法：set_input(wf, "6", "text", "古风少女，雪夜，水墨")

    Args:
        workflow: workflow dict（原地修改）
        node_id:  节点 id（字符串）
        key:      参数名
        value:    新值
    """),

    ("image_gen.py", "queue_prompt",
     """把 workflow 提交给 ComfyUI，返回 prompt_id。

    Args:
        workflow: 完整 workflow dict
        client_id: 可选，用于 /history 查询时的会话标识

    Returns:
        prompt_id（字符串），后面用它轮询出图结果。

    Raises:
        ComfyError: 提交失败（ComfyUI 没起、workflow 不合法等）。
    """),

    ("config.py", "env",
     """读一个配置项，带默认值。

    优先级：环境变量 > .env > 传入的默认值。
    数值型会自动转成 int / float（看 default 的类型）。

    Args:
        key:     配置名
        default: 默认值（也用来决定类型）
    """),

    ("core/face_memory.py", "cosine",
     """余弦相似度（numpy 版，超快）。

    有 numpy 用向量化，没有就退回纯 Python 逐项算。
    长度不一致直接返回 0（不报错，避免一条坏数据拖垮整批）。

    Args:
        a: 向量 1（list[float]）
        b: 向量 2（list[float]）

    Returns:
        [-1, 1] 之间的相似度。
    """),
]

print("=" * 70)
print("给后端公共函数补 docstring")
print("=" * 70)

done = 0
skip = 0
missing = 0

for rel, fn, doc in DOCS:
    p = SRC / rel
    if not p.exists():
        print("  ⚠️ 文件不存在:", rel)
        missing += 1
        continue

    lines = p.read_text(encoding="utf-8").split("\n")

    # 找 def xxx( 或 async def xxx(
    target = None
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("def %s(" % fn) or \
                ln.lstrip().startswith("async def %s(" % fn):
            target = i
            break
    if target is None:
        print("  ⚠️ %s 里找不到 %s" % (rel, fn))
        missing += 1
        continue

    # 已经有 docstring 就跳过（def 行后 1-2 行是 """）
    nxt = lines[target + 1].strip() if target + 1 < len(lines) else ""
    if nxt.startswith('"""') or nxt.startswith("'''"):
        skip += 1
        continue

    # 缩进（def 那行的前导空格 + 4）
    indent = len(lines[target]) - len(lines[target].lstrip())
    base = " " * (indent + 4)

    # 生成 docstring 行
    doc_lines = doc.strip().split("\n")
    block = [base + '"""' + doc_lines[0]]
    for dl in doc_lines[1:]:
        block.append((base + dl) if dl.strip() else "")
    block.append(base + '"""')

    # 插到 def 行后面
    for k, bl in enumerate(block):
        lines.insert(target + 1 + k, bl)

    p.write_text("\n".join(lines), encoding="utf-8")
    done += 1
    print("  ✅ %-24s %s" % (rel, fn))

print()
print("  补了 %d 个，跳过 %d 个（已有），缺失 %d 个" % (done, skip, missing))

# 编译检查
import py_compile
bad = []
for rel, _, _ in DOCS:
    p = SRC / rel
    if not p.exists():
        continue
    try:
        py_compile.compile(str(p), doraise=True)
    except Exception as exc:  # noqa: BLE001
        bad.append((rel, str(exc)[:150]))
if bad:
    for r, e in bad:
        print("  ❌ %s: %s" % (r, e))
else:
    print("  ✅ 涉及的文件全部编译通过")
