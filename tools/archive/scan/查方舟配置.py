# -*- coding: utf-8 -*-
"""检查火山方舟配置状态。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

print("=" * 70)
print("火山方舟配置")
print("=" * 70)
print()

for n in ('ARK_API_KEY', 'ARK_BASE_URL'):
    v = getattr(config, n, '')
    if n == 'ARK_API_KEY' and v:
        print("  %-14s = %s...%s  (长度 %d)"
              % (n, v[:10], v[-4:], len(v)))
    else:
        print("  %-14s = %r" % (n, v or '<空>'))

print()
print("=" * 70)
print("图像 / 视频模型配置")
print("=" * 70)
print()

for n in ('DOUBAO_IMAGE_MODEL', 'DOUBAO_IMAGE_SIZE',
          'DOUBAO_IMAGE_PRICE', 'DOUBAO_IMAGE_WATERMARK',
          'DOUBAO_VIDEO_MODEL', 'DOUBAO_VIDEO_RESOLUTION'):
    print("  %-24s = %r" % (n, getattr(config, n, '<无>')))

print()
print("=" * 70)
print("doubao 插件支持的模型")
print("=" * 70)
print()

try:
    from manju.plugins.image import doubao as dimg

    for attr in ('MODELS', 'SIZES', 'PRICE'):
        if hasattr(dimg, attr):
            v = getattr(dimg, attr)
            print("  image.%s:" % attr)
            if isinstance(v, dict):
                for k, val in v.items():
                    print("    %-32s %s" % (k, val))
            else:
                print("    %r" % (v,))
except Exception as e:
    print("  加载失败:", e)

print()
try:
    from manju.plugins.video import jimeng as dvid
    for attr in ('MODELS', 'PRICE', 'RESOLUTIONS'):
        if hasattr(dvid, attr):
            v = getattr(dvid, attr)
            print("  video.%s:" % attr)
            if isinstance(v, dict):
                for k, val in v.items():
                    print("    %-32s %s" % (k, val))
            else:
                print("    %r" % (v,))
except Exception as e:
    print("  video 加载失败:", e)

print()
print("=" * 70)
print(".env 文件")
print("=" * 70)
print()
import os
env_path = os.path.join(r'D:\deepseek文件区\manju', '.env')
if os.path.exists(env_path):
    for line in open(env_path, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '=' in line:
            k, v = line.split('=', 1)
            if 'KEY' in k.upper() or 'SECRET' in k.upper():
                print("  %-24s = %s...%s" % (k, v[:8], v[-4:])
                      if len(v) > 12 else "  %-24s = %r" % (k, v))
            else:
                print("  %-24s = %s" % (k, v))
else:
    print("  .env 不存在")
