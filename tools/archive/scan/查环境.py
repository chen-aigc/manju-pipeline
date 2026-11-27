# -*- coding: utf-8 -*-
"""检查 manju venv 与 ComfyUI venv 里可用的图像/分割相关包"""
import sys
import importlib

sys.stdout.reconfigure(encoding='utf-8')

MODS = [
    'numpy', 'PIL', 'scipy', 'skimage', 'cv2', 'torch', 'torchvision',
    'onnxruntime', 'rembg', 'transformers', 'segment_anything',
    'ultralytics', 'timm', 'einops', 'safetensors', 'diffusers',
]

print('Python:', sys.version.split()[0])
print('环境:', sys.prefix)
print()
for m in MODS:
    try:
        mod = importlib.import_module(m)
        v = getattr(mod, '__version__', '')
        print('  OK   %-18s %s' % (m, v))
    except Exception:
        print('  --   %-18s' % m)
