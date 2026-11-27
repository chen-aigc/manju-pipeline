# -*- coding: utf-8 -*-
"""统计真实实现 vs 占位实现。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

PLACEHOLDER = {
    'mock', 'manual', 'null', 'none', 'placeholder', 'console',
}

KINDS = {
    'script': ['deepseek', 'doubao', 'glm', 'kimi', 'manual', 'mock',
               'ollama', 'openai', 'qwen', 'siliconflow'],
    'image': ['comfyui', 'doubao', 'manual', 'openai_image', 'placeholder',
              'realistic', 'sdwebui', 'sdxl'],
    'video': ['blender', 'hailuo', 'jimeng', 'kling', 'manual', 'null',
              'vidu'],
    'tts': ['edge', 'manual', 'mock', 'volc'],
    'bgm': ['library', 'manual', 'none', 'synth'],
    'edit': ['auto_cut', 'lipsync', 'manual', 'pack', 'rhythm'],
    'log': ['console', 'csv', 'excel', 'jsonl'],
}

print("=" * 72)
print("插件统计")
print("=" * 72)

total = 0
real = 0
ph = 0

for kind, names in KINDS.items():
    rs = [n for n in names if n not in PLACEHOLDER]
    ps = [n for n in names if n in PLACEHOLDER]
    total += len(names)
    real += len(rs)
    ph += len(ps)
    print()
    print("  %s (%d 个)" % (kind, len(names)))
    print("    真实实现 (%d): %s" % (len(rs), ', '.join(rs)))
    if ps:
        print("    占位实现 (%d): %s  ← 功能性占位" % (len(ps), ', '.join(ps)))

print()
print("=" * 72)
print("  合计: %d 个" % total)
print("    真实实现: %d" % real)
print("    占位实现: %d" % ph)
print("=" * 72)
