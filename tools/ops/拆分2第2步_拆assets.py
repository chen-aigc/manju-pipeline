# -*- coding: utf-8 -*-
# [已归档] 本脚本操作的历史副本目录（manju_split2/manju_refactor/it-monitor-fix）已归档到
#   D:\deepseek文件区\_旧项目归档_20270102\（bundle/diff/zip），原目录已移除；当前主线不依赖本脚本。
#   如需运行：先按归档 README 恢复对应目录，或把脚本内路径改成你的目录。
"""拆分第 2 步：assets.py（650 行 / 13 路由）→ assets / manual / pack。

为什么拆它：
    现在 routers/ 里最大的就是它（650 行），而且里面是三种完全不同的东西：
        素材库（看图/换图/还原/上传）
        人工素材待认领（扫描 → 待认领 → 归位）
        剪映包导出（40 镜 → 5 个子目录 + 时间轴 + SRT）
    三种东西的改动理由不一样，放一起会互相干扰 review。

拆分后：
    assets.py   素材库 5 个路由
    manual.py   人工素材 6 个路由
    pack.py     素材包 2 个路由
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout.reconfigure(encoding="utf-8")

import 拆分工具2 as T  # noqa: E402

R = Path(r"D:\deepseek文件区\manju_split2")
SRC = R / "src/manju/web/routers"

GROUPS = {
    "manual": ("/api/manual",),
    "pack": ("/api/pack",),
}

HEAD_MANUAL = '''# -*- coding: utf-8 -*-
"""人工素材路由（拆分自 assets.py，2026-12-06）。

流程分三步：扫描目录 → 进「待认领」队列 → 人工指定归属后归位。
认不出归属的进待确认队列，不静默丢弃 —— 素材可能很贵（出图/出视频都算钱），
宁可让人多点一下，也不能让它在归位逻辑里被覆盖。
"""
from fastapi import APIRouter, Body, File, HTTPException, UploadFile

from ... import config
from ..helpers import guess_kind as _guess_kind
from ..helpers import read_json as _read_json
from ..paths import chapter_dir as _chapter_dir
from ..paths import proj_dir as _proj_dir
from ..paths import projects_dir

router = APIRouter()

'''

HEAD_PACK = '''# -*- coding: utf-8 -*-
"""素材包导出路由（拆分自 assets.py，2026-12-06）。

导出给剪辑用：按镜号归档成 5 个子目录（画面/配音/BGM/字幕/时间轴），
外加一份 SRT 和一张清单。
为什么后端打包而不是前端下载：40 镜 221 MB，浏览器逐个下载会崩。
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ... import config
from ..paths import projects_dir

router = APIRouter()

'''

HEADS = {"manual": HEAD_MANUAL, "pack": HEAD_PACK}


def main():
    src = SRC / "assets.py"
    t = src.read_text(encoding="utf-8")
    orig = len(t.split("\n"))

    rest, blocks = T.split_routes(t, GROUPS)
    print("  分到路由:")
    for mod, codes in blocks.items():
        print("     %-8s %2d 个" % (mod, len(codes)))
        body = "\n\n".join(T.fix_rel_imports(c) for c in codes)
        p = SRC / ("%s.py" % mod)
        p.write_text(HEADS[mod] + body + "\n", encoding="utf-8")
        print("  ✅ %-10s %3d 行" % (p.name, len(p.read_text(encoding="utf-8").split("\n"))))

    src.write_text(rest, encoding="utf-8")
    print("  assets.py: %d → %d 行" % (orig, len(rest.split("\n"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
