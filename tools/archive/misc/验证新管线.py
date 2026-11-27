# -*- coding: utf-8 -*-
"""验证新管线：定妆照 + 场景色调。

只出图不出视频，成本约 ¥0.8。
验证点：
    1. 定妆照能自动生成
    2. 两个不同镜头里的林越是否长得一样
    3. 场景色调是否自动拼进 prompt
"""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config                       # noqa: E402
from manju.core.characters import CharacterBook  # noqa: E402
from manju.core.scene_style import build_scene_clause  # noqa: E402
from manju.plugins.image.doubao import DoubaoImage     # noqa: E402

OUT = Path(r'D:\deepseek文件区\manju\验证_新管线')
OUT.mkdir(parents=True, exist_ok=True)

SCRIPT_P = Path(
    r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script.json')
script = json.loads(SCRIPT_P.read_text(encoding='utf-8'))

STYLE = getattr(config, 'IMAGE_STYLE_SUFFIX', '') or ''

print("=" * 72)
print("验证新管线")
print("=" * 72)
print()
print("画风后缀:", STYLE[:50] or '(无)')
print()

# ================================================================
# 1. 生成定妆照
# ================================================================
ip = DoubaoImage()
ip.config.update({
    "size": "1080x1920",
    "max_retry": 1,
    "out_path": str(OUT / "_tmp.png"),
    "shot_index": 0,
})

chars_dir = OUT / "characters"
chars_dir.mkdir(exist_ok=True)

book = CharacterBook(OUT, ip, STYLE)
roles = CharacterBook._collect_roles(script)

print("[1] 生成定妆照（%d 个角色）" % len(roles))
print()

for name, desc in roles.items():
    ip.config["out_path"] = str(chars_dir / (book._safe(name) + ".png"))
    t0 = time.time()
    print("  %s: %s" % (name, desc[:60]))
    p = book.ensure(name, desc)
    if p:
        print("    ✅ %.0f KB  %.0f 秒" % (p.stat().st_size / 1024,
                                          time.time() - t0))
    else:
        print("    ❌ %s" % book.failed.get(name, '?'))
print()

# ================================================================
# 2. 用定妆照出 2 镜
# ================================================================
# 镜 1（院门外，只有林越）和 镜 4（院门内，月白+林越）
TARGETS = [1, 4]

print("[2] 出 2 镜（每镜自动带定妆照 + 场景色调）")
print()

for idx in TARGETS:
    shot = None
    for s in script.get('shots') or []:
        if int(s.get('index') or 0) == idx:
            shot = s
            break
    if not shot:
        print("  镜 %d 不存在" % idx)
        continue

    # 拼 prompt
    pos = shot.get('image_prompt') or ''
    if not pos:
        pos = shot.get('image_prompt_cn') or ''
    neg = shot.get('negative_prompt') or ''

    # 画风
    if STYLE and STYLE not in pos:
        pos = "%s，%s" % (pos.rstrip("，,。. "), STYLE)

    # 场景色调
    clause = build_scene_clause(script, shot)
    if clause:
        pos = "%s，%s" % (pos.rstrip("，,。. "), clause)

    # 定妆照
    refs = []
    for rname in (shot.get('characters') or []):
        p = book.get(rname)
        if p and p not in refs:
            refs.append(p)

    out_p = OUT / ("shot_%02d.png" % idx)
    ip.config.update({
        "out_path": str(out_p),
        "shot_index": idx,
        "use_ref": bool(refs),
    })

    print("  镜 %02d  %s / %s" % (idx, shot.get('shot_type') or '-',
                                 shot.get('scene') or '-'))
    print("    角色: %s" % ', '.join(shot.get('characters') or []))
    print("    参考图: %d 张" % len(refs))
    print("    场景色调: %s" % (clause or '(无)'))
    print("    prompt: %s..." % pos[:80])

    t0 = time.time()
    try:
        res = ip.generate(pos, neg, -1, "1080x1920",
                          ref_image=(refs if refs else None))
        print("    ✅ %.0f KB  %.0f 秒" % (Path(res.path).stat().st_size / 1024,
                                          time.time() - t0))
    except Exception as exc:  # noqa: BLE001
        print("    ❌ %s" % str(exc)[:150])
    print()

print("=" * 72)
print("完成")
print("=" * 72)
for f in sorted(OUT.rglob('*.png')):
    print("  %-40s %6.0f KB" % (str(f.relative_to(OUT)), f.stat().st_size / 1024))
