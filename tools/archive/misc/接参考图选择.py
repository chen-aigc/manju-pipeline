# -*- coding: utf-8 -*-
"""把 IP-Adapter 参考图选择接入正式出图流程

规则：
    空镜 / 无人物      → None（不挂 IP-Adapter）
    单人镜头           → 该角色的定妆照
    双人及以上镜头     → 双人参考图（chars/双人_月白林越.png）
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

CFG = r'D:\deepseek文件区\manju\src\manju\config.py'
IMG = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
log = []

# ---------- config：参考图目录 ----------
c = io.open(CFG, encoding='utf-8').read()
c0 = c
if 'CHARS_DIR' not in c:
    anchor = 'SDXL_IPADAPTER_WEIGHT = float(env("SDXL_IPADAPTER_WEIGHT", "0.75"))'
    if anchor in c:
        c = c.replace(anchor, anchor + '''

# 角色定妆照目录（IP-Adapter 参考图）
# 文件名约定：<角色名>_<序号>.png 自动匹配；双人镜用 双人_月白林越.png
CHARS_DIR = env("CHARS_DIR",
                str(ROOT / "projects" / "断剑月白" / "chapter_001" / "chars"))
PAIR_REF_NAME = env("PAIR_REF_NAME", "双人_月白林越.png")''', 1)
        log.append('OK   config: CHARS_DIR / PAIR_REF_NAME')
    else:
        log.append('SKIP config: 锚点未命中')
else:
    log.append('SKIP config: 已存在')
if c != c0:
    io.open(CFG, 'w', encoding='utf-8').write(c)

# ---------- image_gen：参考图选择 ----------
t = io.open(IMG, encoding='utf-8').read()
t0 = t

FN = '''
def ref_image_for_shot(shot):
    """按镜头角色自动挑 IP-Adapter 参考图。

    返回 None（不挂）/ 图片文件名（已上传到 ComfyUI input 的名字）。
    调用前需保证文件已在 ComfyUI 的 input 目录（由 ensure_refs_uploaded 负责）。
    """
    chars = [str(x).strip() for x in (shot.get("characters") or []) if str(x).strip()]
    st = str(shot.get("shot_type") or "")
    if st in ("空镜", "死物") or not chars:
        return None
    if len(chars) >= 2:
        return "__PAIR__"
    return "__CHAR__" + chars[0]


def list_char_refs():
    """扫描 CHARS_DIR，返回 {角色名: 文件路径} 与双人参考图路径。"""
    d = Path(getattr(config, "CHARS_DIR", ""))
    out, pair = {}, None
    if not d.exists():
        return out, pair
    for p in sorted(d.glob("*.png")):
        stem = p.stem
        if stem.startswith("_"):
            continue
        if stem == getattr(config, "PAIR_REF_NAME", "双人_月白林越"):
            pair = p
            continue
        # <角色名>_<序号> ：取序号最大的一张
        if "_" in stem:
            name, _, num = stem.rpartition("_")
            if num.isdigit():
                if name not in out or int(num) > int(out[name][1]):
                    out[name] = (p, num)
    return {k: v[0] for k, v in out.items()}, pair


'''

if 'def ref_image_for_shot' not in t:
    anchor = 'def build_prompts_model(shot, model):'
    if anchor in t:
        t = t.replace(anchor, FN.lstrip('\n') + anchor, 1)
        log.append('OK   image_gen: 新增 ref_image_for_shot / list_char_refs')
    else:
        log.append('SKIP image_gen: build_prompts_model 锚点未命中')
else:
    log.append('SKIP image_gen: 已存在')

if t != t0:
    io.open(IMG, 'w', encoding='utf-8').write(t)
    print('image_gen 已写入 %d -> %d' % (len(t0), len(t)))
print()
for l in log:
    print(' ', l)

# ---------- 验证 ----------
sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    sys.modules.pop(m, None)
import json
import manju.config as cc
import manju.image_gen as ig

refs, pair = ig.list_char_refs()
print()
print('CHARS_DIR =', cc.CHARS_DIR)
print('角色参考图:')
for k, v in refs.items():
    print('   %-8s %s' % (k, v.name))
print('双人参考图:', pair.name if pair else '无')

j = json.load(open(r'D:\deepseek文件区\manju\projects\断剑月白\chapter_001\script_优化版2.json', encoding='utf-8'))
print()
print('镜头 → 参考图：')
for i in (6, 14, 22, 34, 40):
    s = j['shots'][i - 1]
    print('   #%-2d %-4s %-12s -> %s' % (i, s['shot_type'],
                                         ','.join(s.get('characters') or []) or '无',
                                         ig.ref_image_for_shot(s)))
