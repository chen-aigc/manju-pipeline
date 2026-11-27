# -*- coding: utf-8 -*-
"""测试火山方舟 TTS 插件。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import tempfile
from pathlib import Path

print("=" * 70)
print("方舟 TTS 测试")
print("=" * 70)
print()

from manju.plugins import registry

registry.load_all(force=True)
snap = registry.registry_snapshot()
print("TTS 插件:", snap.get('tts'))
print()

from manju.plugins.tts.ark import ArkTTS, VOICES

p = ArkTTS()
print("available:", p.available())
print("可用音色:", len(VOICES), "个")
print()

if not p.available():
    print("❌ ARK_API_KEY 未配置")
    sys.exit(1)

out = Path(tempfile.mkdtemp(prefix='ark_tts_')) / 'test.mp3'

# 测试台词（用剧本里的）
texts = [
    ("疼就说。", "zh_female_shuangkuaisisi_moon_bigtts"),
    ("不疼。", "zh_male_yangguangqingnian_moon_bigtts"),
]

for i, (text, voice) in enumerate(texts, 1):
    print("-" * 70)
    print("[%d] %s  （音色：%s）" % (i, text, VOICES.get(voice, voice)))
    print("-" * 70)

    out_i = out.parent / ('test_%d.mp3' % i)
    try:
        inst = ArkTTS(config={'out_path': str(out_i)})
        res = inst.synthesize(text, voice=voice)

        print("  ✅ 成功")
        print("     文件:", res.path)
        print("     大小: %.1f KB" % (Path(res.path).stat().st_size / 1024))
        print("     时长: %.2f 秒" % res.duration)
        print("     成本: %s 元" % getattr(res.cost, 'yuan', '?'))
        print("     耗时: %.1f 秒" % res.elapsed)

    except Exception as e:
        print("  ❌ 失败:", type(e).__name__)
        print("  ", str(e)[:400])

    print()

print("=" * 70)
print("输出目录:", out.parent)
print("=" * 70)
