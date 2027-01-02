# -*- coding: utf-8 -*-
"""关键道具库：把跨镜重复出现的道具固定下来，出图时补上外观。

为什么需要：

    现在道具信息全靠 image_prompt 的自然语言描述。
    实测镜 07 写了「铜盆、温水、粗布巾」，镜 08 只写了「铜盆」，
    镜 10 又出现一次但没提材质——同一个铜盆在三镜里长得不一样。

    memory.props 一直是空的，所以从来没有「道具记忆」这一层。
    但道具和角色一样需要一致性：剑还是那把剑，碗还是那个碗。

怎么用：

    1. 从剧本的 props_in_frame 里统计出「跨镜重复出现」的道具
    2. 人工（或 LLM）给每个关键道具写一句外观
    3. 存进 memory.props
    4. 出图时，该镜的 props_in_frame 里有这个道具，就把它拼进上下文

为什么只挑「重复出现」的：

    props_in_frame 里有「积雪台阶」「伸出的一手」这种一次性的东西，
    它们不是道具，是画面元素。只有反复出现的才需要锁定外观。
"""
import json
from collections import Counter
from pathlib import Path

# 这些不是道具，是画面元素或身体部位，永远不进道具库
_NOT_PROPS = {
    "手", "双手", "手背", "手腕", "伸出的手", "冻疮", "冻疮手",
    "伤口", "血痕", "血迹", "雪", "雪花", "积雪台阶", "积雪窗台",
    "街道", "窗户", "窗纸", "门框", "线", "针线",
}


def collect_prop_candidates(script, min_shots=3, skip=None):
    """从剧本里统计跨镜重复出现的道具。

    Args:
        script:       剧本 dict
        min_shots:    至少在几个镜头里出现才算「关键道具」
        skip:         额外要排除的名字

    Returns:
        [{"name": 名字, "count": 出现镜数, "shots": [镜号]}, ...]
        按出现次数降序
    """
    skip_set = set(_NOT_PROPS) | set(skip or ())
    counter = Counter()
    where = {}

    for shot in (script.get("shots") or []):
        idx = int(shot.get("index") or 0)
        # prop + props_in_frame 一起算
        names = []
        if shot.get("prop"):
            names.append(str(shot["prop"]).strip())
        for x in (shot.get("props_in_frame") or []):
            x = str(x).strip()
            if x:
                names.append(x)

        for n in set(names):
            if not n or n in skip_set:
                continue
            counter[n] += 1
            where.setdefault(n, []).append(idx)

    out = []
    for name, cnt in counter.items():
        if cnt >= int(min_shots):
            out.append({
                "name": name,
                "count": cnt,
                "shots": sorted(where.get(name) or []),
            })
    out.sort(key=lambda x: (-x["count"], x["name"]))
    return out


def build_props_memory(script, existing=None, min_shots=3, skip=None):
    """生成（或补全）道具库。

    Args:
        script:   剧本
        existing: memory.props 现有内容（保留已写好的外观）
        min_shots:出现次数门槛
        skip:     额外排除

    Returns:
        新的 props dict：{名字: {"appearance": ..., "shots": [...], "count": n}}
    """
    existing = dict(existing or {})
    cands = collect_prop_candidates(script, min_shots=min_shots, skip=skip)

    out = {}
    for c in cands:
        name = c["name"]
        old = existing.get(name) or {}
        out[name] = {
            # 已有的外观描述优先保留，不覆盖人工写的内容
            "appearance": old.get("appearance")
                          or old.get("appearance_en")
                          or old.get("appearance_prompt")
                          or "",
            "count": c["count"],
            "shots": c["shots"],
        }
    return out


def props_for_shot(shot, props_memory):
    """取某镜需要的道具外观。

    Returns:
        [{"name": ..., "appearance": ...}, ...]
    """
    if not props_memory:
        return []
    names = []
    if shot.get("prop"):
        names.append(str(shot["prop"]).strip())
    for x in (shot.get("props_in_frame") or []):
        x = str(x).strip()
        if x:
            names.append(x)

    out = []
    seen = set()
    for n in names:
        if n in seen or n not in props_memory:
            continue
        seen.add(n)
        info = props_memory[n] or {}
        # 兼容两套字段：prop_lib 自己写 appearance；memory.ensure_prop 写 appearance_en
        appearance = (info.get("appearance")
                      or info.get("appearance_en")
                      or info.get("appearance_prompt")
                      or "")
        out.append({
            "name": n,
            "appearance": str(appearance).strip(),
        })
    return out


def sync_to_memory(project_dir, min_shots=3):
    """把道具库写进 memory.json。

    Returns:
        (新增数, 候选数)
    """
    from ..core import atomic

    project_dir = Path(project_dir)
    mem_p = project_dir / "memory.json"
    ch_dirs = sorted(project_dir.glob("chapter_*"))
    if not mem_p.exists() or not ch_dirs:
        return 0, 0

    script_p = ch_dirs[0] / "script.json"
    if not script_p.exists():
        return 0, 0

    mem = json.loads(mem_p.read_text(encoding="utf-8"))
    script = json.loads(script_p.read_text(encoding="utf-8"))

    old = mem.get("props") or {}
    new = build_props_memory(script, existing=old, min_shots=min_shots)
    mem["props"] = new
    atomic.atomic_write_text(
        mem_p, json.dumps(mem, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return len(new), len(new)
