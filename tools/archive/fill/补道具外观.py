# -*- coding: utf-8 -*-
"""给关键道具补上外观描述，写进 memory.json 的 props。

外观不靠 LLM 猜，全部从剧本里已有的描述提取——
镜 07 写了「铜盆，盆中温水冒着热气」，镜 26 写了「冰冷的铠甲」，
把这些散落在各镜的定性描述收敛成一句固定的外观，才是这一层的意义。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, r"D:\deepseek文件区\manju\src")
from manju.core import atomic
from manju.core.prop_lib import build_props_memory

# 关键道具的外观（从剧本各镜描述里收敛出来的）
APPEARANCE = {
    "油灯": "铜质老油灯，壶身有使用痕迹，火苗昏黄，光晕柔和偏暖",
    "衣袍": "深色粗麻旧衣袍，袖口和衣襟有磨损，布面哑光",
    "湿布": "米白色粗棉布，湿润，边缘有毛边",
    "铜盆": "老铜盆，盆沿有磕碰痕，盆中盛温水，水面有反光和热汽",
    "铠甲": "深色铁甲，甲片上有干涸血污，金属表面哑光，局部有划痕",
}


def main(project_dir):
    project_dir = Path(project_dir)
    mem_p = project_dir / "memory.json"
    ch_dirs = sorted(project_dir.glob("chapter_*"))
    if not mem_p.exists() or not ch_dirs:
        print("找不到 memory.json 或 chapter 目录")
        return 1

    script_p = ch_dirs[0] / "script.json"
    script = json.loads(script_p.read_text(encoding="utf-8"))
    mem = json.loads(mem_p.read_text(encoding="utf-8"))

    old = mem.get("props") or {}
    lib = build_props_memory(script, existing=old, min_shots=3)

    n = 0
    for name, info in lib.items():
        if name in APPEARANCE:
            info["appearance"] = APPEARANCE[name]
            n += 1
        elif not info.get("appearance"):
            print("  ⚠ %s 出现 %d 镜，但没有外观描述"
                  % (name, info.get("count", 0)))

    mem["props"] = lib
    atomic.atomic_write_text(
        mem_p, json.dumps(mem, ensure_ascii=False, indent=2), encoding="utf-8")

    print("道具库已写入 %s" % mem_p)
    print("  共 %d 个道具，其中 %d 个有外观描述" % (len(lib), n))
    print()
    for name, info in lib.items():
        ap = info.get("appearance") or "（无）"
        print("  %-6s %2d 镜  %s" % (name, info.get("count", 0), ap))
    return 0


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else r"D:\deepseek文件区\manju\projects\断剑月白"
    sys.exit(main(d))
