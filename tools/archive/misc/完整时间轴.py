# -*- coding: utf-8 -*-
"""生成完整的配音时间轴（台词 + 旁白）。

输出：
    _timeline_full.json  含所有音频的起止时间
    _ffmpeg_mix.txt      ffmpeg 混音脚本
"""
import json
import shutil
import subprocess
import sys
import glob
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

BASE = Path(r'D:\deepseek文件区\manju')
PROJ = BASE / 'projects' / '断剑月白' / 'chapter_001'
TTS_DIR = BASE / '_tts_管线验证2'
NARR_DIR = BASE / '_tts_旁白'
SCRIPT = PROJ / 'script.json'

FFPROBE = shutil.which('ffprobe')
if not FFPROBE:
    cands = glob.glob(
        r'C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages'
        r'\Gyan.FFmpeg*\**\bin\ffprobe.exe', recursive=True)
    if cands:
        FFPROBE = cands[0]


def dur(path):
    try:
        r = subprocess.run(
            [FFPROBE, '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=nw=1:nk=1', str(path)],
            capture_output=True, text=True, timeout=20)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


# 镜时长（会按实际视频重算）
SHOT_DUR = 4.0

# 读剧本
d = json.loads(SCRIPT.read_text(encoding='utf-8'))

# 收集台词
dialogues = []
for shot in (d.get('shots') or []):
    idx = shot.get('index')
    if idx > 21:
        continue

    # 旁白
    narr = (shot.get('narration') or '').strip()
    if narr:
        dialogues.append({
            'shot': idx, 'type': '旁白',
            'text': narr, 'file': None,
        })

    # 台词
    for dl in (shot.get('dialogues') or []):
        text = (dl.get('text') or '').strip()
        if text:
            dialogues.append({
                'shot': idx, 'type': dl.get('role', '?'),
                'text': text, 'file': None,
            })

# 匹配音频文件
tts_map = {}
if TTS_DIR.exists():
    for f in TTS_DIR.glob('*.mp3'):
        parts = f.stem.split('_')
        if len(parts) >= 2 and parts[1].startswith('镜'):
            try:
                sid = int(parts[1][1:])
                tts_map.setdefault(sid, []).append(f)
            except ValueError:
                pass

narr_map = {}
if NARR_DIR.exists():
    for f in NARR_DIR.glob('*.mp3'):
        parts = f.stem.split('镜')
        if len(parts) >= 2:
            try:
                sid = int(parts[1][:2])
                narr_map[sid] = f
            except ValueError:
                pass

# 分配文件
for item in dialogues:
    sid = item['shot']
    if item['type'] == '旁白':
        item['file'] = narr_map.get(sid)
    else:
        files = tts_map.get(sid) or []
        # 按角色匹配
        for f in files:
            if item['type'] in f.stem:
                item['file'] = f
                break
        if not item['file'] and files:
            item['file'] = files[0]

print("=" * 78)
print("完整配音时间轴")
print("=" * 78)
print()

timeline = []
for item in dialogues:
    if not item['file'] or not Path(item['file']).exists():
        print("  ⚠️ 镜%02d %-6s 「%s」 无音频"
              % (item['shot'], item['type'], item['text'][:14]))
        continue

    d_audio = dur(item['file'])
    # 台词在镜头开始后 0.3 秒，旁白稍晚（让画面先出）
    delay = 0.3 if item['type'] != '旁白' else 0.2
    start = (item['shot'] - 1) * SHOT_DUR + delay

    timeline.append({
        'shot': item['shot'],
        'type': item['type'],
        'text': item['text'],
        'file': str(item['file']),
        'start': round(start, 2),
        'dur': round(d_audio, 2),
    })

# 按开始时间排序
timeline.sort(key=lambda x: x['start'])

print("  %-5s %-6s %-20s %-8s %-8s" %
      ('镜', '类型', '内容', '开始', '时长'))
print("  " + "-" * 72)

for t in timeline:
    print("  %-5d %-6s %-20s %5.1fs   %4.2fs"
          % (t['shot'], t['type'], t['text'][:18],
             t['start'], t['dur']))

print()
print("=" * 78)
print("统计")
print("=" * 78)
print()
print("视频总长: %.1f 秒（%d 镜 × %.1f 秒）"
      % (21 * SHOT_DUR, 21, SHOT_DUR))
print("音频条目: %d" % len(timeline))

narr_total = sum(t['dur'] for t in timeline if t['type'] == '旁白')
dialog_total = sum(t['dur'] for t in timeline if t['type'] != '旁白')
print("  旁白: %d 句, %.2f 秒" %
      (len([t for t in timeline if t['type'] == '旁白']), narr_total))
print("  台词: %d 句, %.2f 秒" %
      (len([t for t in timeline if t['type'] != '旁白']), dialog_total))
print("  总时长: %.2f 秒 (%.0f%%)"
      % (narr_total + dialog_total,
         (narr_total + dialog_total) / (21 * SHOT_DUR) * 100))
print()

# 保存
out = BASE / '_timeline_full.json'
out.write_text(json.dumps(timeline, ensure_ascii=False, indent=2),
               encoding='utf-8')
print("时间轴已保存:", out)

# 生成 ffmpeg 混音脚本
print()
print("=" * 78)
print("ffmpeg 混音方案")
print("=" * 78)
print()
print("思路：把每个音频文件用 adelay 延迟到指定时间点，然后 amix 混合")
print()

# 生成本地音频副本（改名避免中文路径问题）
media_dir = BASE / '_mix_media'
media_dir.mkdir(exist_ok=True)

lines = []
inputs = []
filters = []
mix_inputs = []

for i, t in enumerate(timeline):
    src = Path(t['file'])
    dst = media_dir / ('a%02d.mp3' % i)
    shutil.copy2(src, dst)
    inputs.append(['-i', str(dst)])

    delay_ms = int(t['start'] * 1000)
    filters.append(
        '[%d:a]adelay=%d|%d,volume=1.0[a%d]'
        % (i, delay_ms, delay_ms, i))
    mix_inputs.append('[a%d]' % i)

filter_complex = ';'.join(filters)
if len(mix_inputs) > 1:
    filter_complex += (';' + ''.join(mix_inputs) +
                       'amix=inputs=%d:duration=longest:normalize=0[mix]'
                       % len(mix_inputs))
else:
    filter_complex += ';[a0]anull[mix]'

cmd_parts = ['ffmpeg', '-y']
for inp in inputs:
    cmd_parts.extend(inp)
cmd_parts.extend([
    '-filter_complex', '"%s"' % filter_complex,
    '-map', '"[mix]"',
    '-c:a', 'aac', '-b:a', '192k',
    '"_voice_mix.m4a"',
])

script_path = BASE / '_mix_cmd.txt'
script_path.write_text(' '.join(cmd_parts), encoding='utf-8')

print("命令已保存:", script_path)
print()
print("音频文件已复制到:", media_dir)
