# -*- coding: utf-8 -*-
"""把月白/林越的音色配置写进配置文件。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

ENV = r'D:\deepseek文件区\manju\.env'

WANT = {
    'TTS_PROVIDER': 'ark',
    'VOLC_TTS_VOICE': 'zh_female_tianmeixiaoyuan_uranus_bigtts',
    'TTS_VOICE_WANBAI': 'zh_female_tianmeixiaoyuan_uranus_bigtts',
    'TTS_VOICE_LINYUE': 'zh_male_shaonianzixin_uranus_bigtts',
    'TTS_VOICE_NARRATOR': 'zh_male_yuanboxiaoshu_uranus_bigtts',
}

lines = io.open(ENV, encoding='utf-8').read().split('\n')

existing = {}
for i, line in enumerate(lines):
    s = line.strip()
    if not s or s.startswith('#') or '=' not in s:
        continue
    existing[s.split('=', 1)[0].strip()] = i

changed = []
for k, v in WANT.items():
    if k in existing:
        old = lines[existing[k]].split('=', 1)[1].strip()
        if old != v:
            lines[existing[k]] = '%s=%s' % (k, v)
            changed.append((k, old, v))
    else:
        lines.append('%s=%s' % (k, v))
        changed.append((k, '<无>', v))

io.open(ENV, 'w', encoding='utf-8').write('\n'.join(lines))

print("=" * 70)
print("配音配置已写入")
print("=" * 70)
print()
for k, o, n in changed:
    print("  %-24s %r" % (k, n))
print()
print("角色音色:")
print("  月白     甜美小源（女·少女）")
print("  林越     少年梓辛（男·少年）")
print("  旁白     渊博小叔（男·沉稳）")
print()
print("用法：在剧本的 dialogues 里指定角色，")
print("     管线的 tts 阶段会按角色选音色。")
