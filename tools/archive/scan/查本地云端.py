# -*- coding: utf-8 -*-
"""检查本地 vs 云端插件配置。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config
from manju.plugins import registry

registry.load_all()
snap = registry.registry_snapshot()

print("=" * 70)
print("本地推理 vs 云端 API")
print("=" * 70)
print()

local = {
    'image': ['comfyui', 'sdwebui', 'sdxl', 'realistic'],
    'video': ['blender'],
    'tts': ['edge'],
    'bgm': ['synth'],
    'edit': ['auto_cut', 'rhythm', 'lipsync'],
    'scene3d': ['blender'],
}
print("本地（吃显卡）:")
for kind, names in local.items():
    have = [n for n in snap.get(kind, []) if n in names]
    if have:
        print("  %-10s %s" % (kind, have))

print()
cloud = {
    'script': ['deepseek', 'doubao', 'qwen', 'glm', 'kimi'],
    'image': ['doubao', 'openai_image'],
    'video': ['kling', 'jimeng', 'hailuo', 'vidu'],
    'tts': ['volc'],
}
print("云端（不吃显卡）:")
for kind, names in cloud.items():
    have = [n for n in snap.get(kind, []) if n in names]
    if have:
        print("  %-10s %s" % (kind, have))

print()
print("=" * 70)
print("当前配置")
print("=" * 70)
print()
for n in ('IMAGE_PROVIDER', 'VIDEO_PROVIDER', 'SCRIPT_PROVIDER',
          'TTS_PROVIDER', 'BGM_PROVIDER', 'EDIT_PROVIDER',
          'SCENE3D_PROVIDER', 'COMFY_URL'):
    print("  %-20s = %r" % (n, getattr(config, n, '<无>')))
