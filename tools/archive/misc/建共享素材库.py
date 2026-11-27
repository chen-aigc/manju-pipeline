# -*- coding: utf-8 -*-
"""建立共享素材库。

整理规则：
    角色  → 定妆照（选最好的版本）
    场景  → 按地点分类的关键帧
    分镜  → 每镜的原图
    视频  → 每镜的视频
    成片  → 各版本
    配音  → 台词 + 旁白
    字幕  → SRT/ASS
"""
import json
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
SHARE = BASE / '共享素材'
PROJ = BASE / 'projects' / '断剑月白' / 'chapter_001'

# 清空旧库
if SHARE.exists():
    print("清空旧共享库...")
    shutil.rmtree(SHARE)

DIRS = {
    '角色': ['林越', '月白'],
    '场景': ['雪夜院门外', '破屋屋内', '空镜'],
    '分镜图': [],
    '分镜视频': [],
    '成片': [],
    '配音': ['台词', '旁白'],
    '字幕': [],
}

for top, subs in DIRS.items():
    d = SHARE / top
    d.mkdir(parents=True, exist_ok=True)
    for s in subs:
        (d / s).mkdir(exist_ok=True)

print("目录结构已建：")
for top, subs in DIRS.items():
    print("  %s/" % top)
    for s in subs:
        print("    %s/" % s)
print()

copied = {}

# ================================================================
# 1. 角色定妆照
# ================================================================
print("=" * 70)
print("1. 角色定妆照")
print("=" * 70)
print()

# 林越：三个版本
linyue_versions = [
    ('char_linyue.png', '定妆照_v1_电影写实.png',
     '第一版：电影写实风格，看起来 28-30 岁'),
    ('char_linyue_v2.png', '定妆照_v2_水墨.png',
     '水墨版，看起来 22 岁左右，低头含胸'),
    ('char_linyue_v3.png', '定妆照_v3_少年.png',
     '⭐ 推荐：最年轻，17-18 岁少年感，站直看镜头'),
]

for src_name, dst_name, note in linyue_versions:
    src = PROJ / 'images_v2' / src_name
    if src.exists():
        dst = SHARE / '角色' / '林越' / dst_name
        shutil.copy2(src, dst)
        print("  ✅ %s  (%.0f KB)" % (dst_name, dst.stat().st_size / 1024))

# 月白
wanbai = [
    ('shot_04.png', '定妆照_开门.png',
     '米白襦裙，手扶门框，油灯照侧脸'),
]
for src_name, dst_name, note in wanbai:
    src = PROJ / 'images_v2' / src_name
    if src.exists():
        dst = SHARE / '角色' / '月白' / dst_name
        shutil.copy2(src, dst)
        print("  ✅ %s  (%.0f KB)" % (dst_name, dst.stat().st_size / 1024))

# 角色说明
(SHARE / '角色' / '林越' / '说明.md').write_text(
    '# 林越\n\n'
    '**角色**：主角，满身血污的年轻男子，后来成为将军\n\n'
    '**设定**：18 岁，少年感，剑眉，黑亮眼睛，脸型偏瘦但柔和，'
    '无胡须，皮肤紧致\n\n'
    '**服装**：深色破旧布质长衫，衣襟有暗色血迹，肩头落雪\n\n'
    '**身体状态**：极度疲惫，手上有冻疮和刀伤，脸颊有血痕\n\n'
    '## 三版定妆照\n\n'
    '| 文件 | 年龄感 | 说明 |\n'
    '|---|---|---|\n'
    '| 定妆照_v1_电影写实.png | 28-30 | 太老，不推荐 |\n'
    '| 定妆照_v2_水墨.png | 22 | 低头含胸，符合剧本情绪 |\n'
    '| **定妆照_v3_少年.png** | **17-18** | **⭐ 推荐：最年轻** |\n\n'
    '## 生成 prompt 关键点\n\n'
    '```\n'
    '十八岁少年，脸上有浅浅血痕，没有胡须，没有皱纹，没有沧桑感\n'
    '中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，低饱和浅灰调\n'
    '```\n\n'
    '**避免**：疲惫、沧桑、隐忍、经历过很多（这些词会让模型画老）\n',
    encoding='utf-8')

(SHARE / '角色' / '月白' / '说明.md').write_text(
    '# 月白\n\n'
    '**角色**：女主角，住在破屋里的普通女子，不是剑客\n\n'
    '**设定**：18 岁，清秀温柔，长发披肩带银簪\n\n'
    '**服装**：米白色交领襦裙，外罩浅灰披风，浅青细腰带\n\n'
    '**身份**：缝衣、照顾人，**不持任何兵器**\n\n'
    '## 定妆照\n\n'
    '| 文件 | 说明 |\n'
    '|---|---|\n'
    '| 定妆照_开门.png | 手扶门框，油灯照侧脸 |\n\n'
    '## 注意\n\n'
    '- 旧素材里的"剑客月白"是**错的**，剧本里她是缝衣女子\n'
    '- 不要写"侠女""剑客""持剑"',
    encoding='utf-8')

print()

# ================================================================
# 2. 场景
# ================================================================
print("=" * 70)
print("2. 场景")
print("=" * 70)
print()

SCENES = {
    '雪夜院门外': ['shot_01.png', 'shot_02.png', 'shot_03.png'],
    '破屋屋内': ['shot_06.png', 'shot_07.png', 'shot_15.png', 'shot_20.png'],
    '空镜': ['shot_14.png'],
}

for scene_name, files in SCENES.items():
    print("  %s:" % scene_name)
    for f in files:
        src = PROJ / 'images_v2' / f
        if src.exists():
            dst = SHARE / '场景' / scene_name / f
            shutil.copy2(src, dst)
            print("    ✅ %s" % f)

print()

# ================================================================
# 3. 分镜图 / 视频
# ================================================================
print("=" * 70)
print("3. 分镜")
print("=" * 70)
print()

n_img = 0
for i in range(1, 22):
    src = PROJ / 'images_v2' / ('shot_%02d.png' % i)
    if src.exists():
        shutil.copy2(src, SHARE / '分镜图' / ('shot_%02d.png' % i))
        n_img += 1
print("  分镜图: %d 张" % n_img)

n_vid = 0
for i in range(1, 22):
    src = PROJ / 'videos_v2' / ('shot_%02d.mp4' % i)
    if src.exists():
        shutil.copy2(src, SHARE / '分镜视频' / ('shot_%02d.mp4' % i))
        n_vid += 1
print("  分镜视频: %d 段" % n_vid)
print()

# ================================================================
# 4. 成片
# ================================================================
print("=" * 70)
print("4. 成片")
print("=" * 70)
print()

FINALS = [
    (PROJ / '断剑月白_第一章_雪夜.mp4', '完整版_85秒_带台词配音.mp4'),
    (PROJ / '断剑月白_无声版.mp4', '无声版_85秒.mp4'),
    (BASE / '字幕输出' / '断剑月白_字幕版.mp4', '用户剪辑版_81秒_4K_带字幕.mp4'),
]

for src, name in FINALS:
    if src.exists():
        dst = SHARE / '成片' / name
        shutil.copy2(src, dst)
        print("  ✅ %-32s %.0f MB" % (name, dst.stat().st_size / 1e6))

print()

# ================================================================
# 5. 配音
# ================================================================
print("=" * 70)
print("5. 配音")
print("=" * 70)
print()

# 台词（18 句，含时间点）
tts_dir = BASE / '_tts_管线验证2'
n = 0
if tts_dir.exists():
    for f in sorted(tts_dir.glob('*.mp3')):
        shutil.copy2(f, SHARE / '配音' / '台词' / f.name)
        n += 1
print("  台词: %d 个" % n)

# 旁白
narr_dir = BASE / '_tts_旁白'
n2 = 0
if narr_dir.exists():
    for f in sorted(narr_dir.glob('*.mp3')):
        shutil.copy2(f, SHARE / '配音' / '旁白' / f.name)
        n2 += 1
print("  旁白: %d 个" % n2)
print()

# 音色说明
(SHARE / '配音' / '音色配置.md').write_text(
    '# 配音音色\n\n'
    '| 角色 | 音色 | ID | 说明 |\n'
    '|---|---|---|---|\n'
    '| 月白 | 甜美小源 | `zh_female_tianmeixiaoyuan_uranus_bigtts` | 女·少女 |\n'
    '| 林越 | 清爽男大 | `zh_male_qingshuangnanda_uranus_bigtts` | 男·少年 |\n'
    '| 旁白 | 渊博小叔 | `zh_male_yuanboxiaoshu_uranus_bigtts` | 男·沉稳 |\n\n'
    '## 情绪参数\n\n'
    '```python\n'
    'emotion = "tender"      # 温柔\n'
    'emotion_scale = 1.0     # 必须显式传 1.0，否则无效果\n'
    '```\n\n'
    '**实测**：不传 scale 情绪无效；传 0.5 报错；1.0 生效；2.0 无效\n',
    encoding='utf-8')

# ================================================================
# 6. 字幕
# ================================================================
print("=" * 70)
print("6. 字幕")
print("=" * 70)
print()

sub_dir = BASE / '字幕输出'
if sub_dir.exists():
    for name in ('断剑月白.srt', '断剑月白.ass'):
        src = sub_dir / name
        if src.exists():
            shutil.copy2(src, SHARE / '字幕' / name)
            print("  ✅ %s" % name)
print()

# ================================================================
# 7. 剧本
# ================================================================
(SHARE / '剧本.json').symlink_to(PROJ / 'script.json') if False else \
    shutil.copy2(PROJ / 'script.json', SHARE / '剧本.json')
print("  ✅ 剧本.json")

# ================================================================
# 8. 索引
# ================================================================
print()
print("=" * 70)
print("生成索引")
print("=" * 70)
print()

def tree_size(d):
    return sum(f.stat().st_size for f in d.rglob('*') if f.is_file())

lines = ['# 共享素材库', '']
lines.append('《断剑月白》第一章 · 全部素材')
lines.append('')
lines.append('| 目录 | 内容 | 数量 | 大小 |')
lines.append('|---|---|---|---|')

for top in DIRS:
    d = SHARE / top
    files = [f for f in d.rglob('*') if f.is_file()]
    lines.append('| **%s** | %s | %d 个 | %.0f MB |'
                 % (top, '、'.join(DIRS[top]) or '-', len(files),
                    tree_size(d) / 1e6))

lines.append('')
lines.append('---')
lines.append('')
lines.append('## 快速索引')
lines.append('')
lines.append('### 角色定妆照')
lines.append('')
lines.append('```')
lines.append('角色/林越/定妆照_v3_少年.png     ⭐ 推荐')
lines.append('角色/月白/定妆照_开门.png')
lines.append('```')
lines.append('')
lines.append('### 成片')
lines.append('')
lines.append('```')
lines.append('成片/用户剪辑版_81秒_4K_带字幕.mp4   ← 面试用这个')
lines.append('成片/完整版_85秒_带台词配音.mp4')
lines.append('成片/无声版_85秒.mp4')
lines.append('```')
lines.append('')
lines.append('### 音色')
lines.append('')
lines.append('- 月白：甜美小源')
lines.append('- 林越：清爽男大')
lines.append('- 旁白：渊博小叔')

(SHARE / '索引.md').write_text('\n'.join(lines), encoding='utf-8')

total = tree_size(SHARE)
print("✅ 索引已生成")
print()
print("=" * 70)
print("共享库总大小: %.0f MB" % (total / 1e6))
print("位置: %s" % SHARE)
print("=" * 70)
