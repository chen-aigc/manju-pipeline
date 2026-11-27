# -*- coding: utf-8 -*-
"""设计配音时间轴：每句台词放在哪个镜头的什么位置。

视频：21 镜 × 4 秒 = 84 秒
配音：18 句，总时长约 14 秒

策略：
    1. 每句台词放在对应镜头的开头
    2. 旁白单独处理
    3. 留出静默让观众消化
"""
import json
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
TTS_DIR = BASE / '_tts_管线验证2'
SCRIPT = (BASE / 'projects' / '断剑月白' / 'chapter_001' / 'script.json')

import glob
import shutil

FFPROBE = shutil.which('ffprobe')
if not FFPROBE:
    cands = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffprobe.exe', recursive=True)
    if cands:
        FFPROBE = cands[0]


def audio_duration(path):
    """探测音频时长。"""
    try:
        r = subprocess.run(
            [FFPROBE, '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=nw=1:nk=1', str(path)],
            capture_output=True, text=True, timeout=20)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


# 读剧本
d = json.loads(SCRIPT.read_text(encoding='utf-8'))

# 台词 → 镜头映射
lines = []
for shot in (d.get('shots') or []):
    idx = shot.get('index')
    if idx > 21:
        continue  # 只做前 21 镜

    for dl in (shot.get('dialogues') or []):
        text = (dl.get('text') or '').strip()
        if text:
            lines.append({
                'shot': idx,
                'role': dl.get('role', '?'),
                'text': text,
            })

# 找到对应配音文件
print("=" * 74)
print("配音时间轴设计")
print("=" * 74)
print()

SHOT_DUR = 4.0  # 每镜 4 秒

# 找配音文件（文件名带镜号）
tts_map = {}
if TTS_DIR.exists():
    for f in TTS_DIR.glob('*.mp3'):
        # 文件名格式: 01_镜04_月白.mp3
        parts = f.stem.split('_')
        if len(parts) >= 2 and parts[1].startswith('镜'):
            try:
                sid = int(parts[1][1:])
                tts_map[sid] = f
            except ValueError:
                pass

print("找到 %d 个配音文件（对应 %d 个台词）"
      % (len(tts_map), len(lines)))
print()

# 设计时间轴
timeline = []
for ln in lines:
    sid = ln['shot']
    f = tts_map.get(sid)

    if not f:
        print("  ⚠️ 镜%02d %s 「%s」 无配音"
              % (sid, ln['role'], ln['text'][:12]))
        continue

    dur = audio_duration(f)
    # 台词放在镜头开始后 0.3 秒（给画面一个瞬间）
    start = (sid - 1) * SHOT_DUR + 0.3

    timeline.append({
        'shot': sid,
        'role': ln['role'],
        'text': ln['text'],
        'file': str(f),
        'start': round(start, 2),
        'dur': round(dur, 2),
    })

print("时间轴:")
print()
print("  %-6s %-6s %-16s %-8s %-8s" %
      ('镜', '角色', '台词', '开始', '时长'))
print("  " + "-" * 60)

for t in timeline:
    print("  %-6d %-6s %-16s %5.1fs   %4.2fs"
          % (t['shot'], t['role'], t['text'][:14],
             t['start'], t['dur']))

print()
print("=" * 74)
print("统计")
print("=" * 74)
print()
print("视频总长: %.1f 秒 (21 镜 × 4 秒)" % (21 * SHOT_DUR))
print("台词总数: %d 句" % len(timeline))
print("配音总时长: %.2f 秒" % sum(t['dur'] for t in timeline))
print("占视频长度: %.1f%%"
      % (sum(t['dur'] for t in timeline) / (21 * SHOT_DUR) * 100))
print()

# 保存时间轴
out_json = BASE / '_timeline.json'
out_json.write_text(
    json.dumps(timeline, ensure_ascii=False, indent=2),
    encoding='utf-8')
print("时间轴已保存:", out_json)
