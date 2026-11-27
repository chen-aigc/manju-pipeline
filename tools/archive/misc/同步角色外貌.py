# -*- coding: utf-8 -*-
"""把 script.json 的 character_profiles 同步进 memory.json 的 appearance。

为什么需要这个：
    memory.json 里林越的 appearance_en 是空的，出图时上下文只有
    「- 林越：seed=690357」——模型只知道有个叫林越的人，不知道他长什么样。
    而 script.json 的 character_profiles 里写得很全：
        年龄 / 发 / 脸 / 衣着 / 体型 / 状态

    两边断开了。memory 只在 create 时收 appearance，之后从不更新。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core import atomic


def profile_to_cn(pf):
    """中文外貌描述（拼进 appearance_prompt）。"""
    keys = ("age", "hair", "face", "outfit", "build")
    return "，".join(str(pf.get(k)) for k in keys if pf.get(k))


def profile_to_en(pf):
    """英文 prompt 短语（拼进 appearance_en）。

    只挑模型最能听懂的几项：性别+发型+脸+衣着+体型。
    中文原样保留一部分是有意的——Seedream 对中文理解不错，
    混一点中文反而比生硬翻译准确。
    """
    if not pf:
        return ""
    bits = []
    age = str(pf.get("age") or "")
    if "少年" in age or "少男" in age:
        bits.append("1boy, young man")
    elif "少女" in age:
        bits.append("1girl, young woman")
    elif "男子" in age or "男" in age:
        bits.append("1man")
    elif "女子" in age or "女" in age:
        bits.append("1woman")

    hair = str(pf.get("hair") or "")
    if hair:
        bits.append(hair.split("，")[0])
    face = str(pf.get("face") or "")
    if face:
        bits.append(face.split("，")[0])
    outfit = str(pf.get("outfit") or "")
    if outfit:
        bits.append(outfit.split("，")[0])
    build = str(pf.get("build") or "")
    if build:
        bits.append(build.split("，")[0])
    return ", ".join(b for b in bits if b)


def main(project_dir):
    project_dir = Path(project_dir)
    mem_p = project_dir / "memory.json"
    ch_p = project_dir / "chapter_001" / "script.json"
    if not mem_p.exists():
        print("找不到 %s" % mem_p)
        return 1
    if not ch_p.exists():
        print("找不到 %s" % ch_p)
        return 1

    mem = json.loads(mem_p.read_text(encoding="utf-8"))
    script = json.loads(ch_p.read_text(encoding="utf-8"))
    profiles = script.get("character_profiles") or {}
    chars = mem.get("characters") or {}

    changed = 0
    for name, c in chars.items():
        if c.get("appearance_en"):
            print("  %s: 已有 appearance_en，跳过" % name)
            continue
        pf = profiles.get(name) or {}
        if not pf:
            print("  %s: script 里没有 profile，跳过" % name)
            continue
        cn = profile_to_cn(pf)
        en = profile_to_en(pf)
        if cn and not c.get("appearance_prompt"):
            c["appearance_prompt"] = cn
        if en:
            c["appearance_en"] = en
        changed += 1
        print("  ✅ %s" % name)
        print("     中文: %s" % cn[:100])
        print("     英文: %s" % en[:100])

    if changed:
        atomic.atomic_write_text(
            mem_p, json.dumps(mem, ensure_ascii=False, indent=2),
            encoding="utf-8")
        print("\n已保存 %s（改动 %d 个角色）" % (mem_p, changed))
    else:
        print("\n没有需要改的")
    return 0


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else r"D:\deepseek文件区\manju\projects\断剑月白"
    sys.exit(main(d))
