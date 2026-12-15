# -*- coding: utf-8 -*-
"""全面测试男声，为林越选最佳音色。"""
import os
import base64
import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

TOKEN = os.environ.get('VOLC_TTS_TOKEN', '')
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
OUT = Path(r'D:\deepseek文件区\manju\_tts_男声全集')
OUT.mkdir(exist_ok=True)

# 男声候选
MALE_VOICES = [
    ("zh_male_shaonianzixin_uranus_bigtts", "少年梓辛", "少年"),
    ("zh_male_yangguangqingnian_uranus_bigtts", "阳光青年", "清亮"),
    ("zh_male_yuanboxiaoshu_uranus_bigtts", "渊博小叔", "沉稳"),
    ("zh_male_beijingxiaoye_uranus_bigtts", "北京小爷", "爽朗"),
    ("zh_male_jingqiangkanye_uranus_bigtts", "京腔侃爷", "俏皮"),
    ("zh_male_ruyayichen_uranus_bigtts", "儒雅亦然", "儒雅"),
    ("zh_male_wennuanahu_uranus_bigtts", "温暖阿虎", "温暖"),
    ("zh_male_ahu_uranus_bigtts", "阿虎", "低沉"),
    ("zh_male_xiaoming_uranus_bigtts", "小明", "少年"),
    ("zh_male_qingshuangnanda_uranus_bigtts", "清爽男大", "清爽"),
    ("zh_male_lengkugege_uranus_bigtts", "冷酷哥哥", "冷"),
    ("zh_male_chunhou_uranus_bigtts", "醇厚", "醇厚"),
    ("zh_male_silang_uranus_bigtts", "思朗", "温润"),
    ("zh_male_jieshuonansheng_uranus_bigtts", "解说男声", "清晰"),
    ("zh_male_lanxiaoyang_uranus_bigtts", "蓝小洋", "磁性"),
]

# 林越的关键台词
TEXTS = [
    ("不疼。", "tender", "隐忍"),
    ("好。", "tender", "郑重"),
]


def synth(text, speaker, emotion):
    ap = {'format': 'mp3', 'sample_rate': 24000,
          'emotion_scale': 1.0}
    if emotion:
        ap['emotion'] = emotion

    payload = {
        'user': {'uid': 'manju'},
        'req_params': {
            'text': text,
            'speaker': speaker,
            'audio_params': ap,
        },
    }
    headers = {
        'X-Api-Key': TOKEN,
        'X-Api-Resource-Id': 'seed-tts-2.0',
        'X-Api-Request-Id': str(uuid.uuid4()),
        'Content-Type': 'application/json',
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        return None, 'HTTP %d' % e.code
    except Exception as e:
        return None, repr(e)[:40]

    chunks = []
    for line in raw.decode('utf-8', 'replace').split('\n'):
        line = line.strip()
        if line.startswith('data:'):
            line = line[5:].strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            b64 = obj.get('data')
            if isinstance(b64, str) and b64:
                try:
                    d = base64.b64decode(b64)
                    if d:
                        chunks.append(d)
                except Exception:
                    pass
    if chunks:
        return b''.join(chunks), None
    return None, 'no audio'


print("=" * 74)
print("男声全集测试（为林越选音色）")
print("=" * 74)
print()

ok = []
fail = []

for speaker, label, desc in MALE_VOICES:
    # 用第一句测可用性
    text, emotion, tag = TEXTS[0]
    audio, err = synth(text, speaker, emotion)

    if audio:
        # 保存
        out = OUT / ('%s_%s.mp3' % (label, desc))
        out.write_bytes(audio)
        print("  ✅ %-10s %-4s  %5.1f KB" % (label, desc, len(audio) / 1024))
        ok.append((speaker, label, desc))
    else:
        print("  ❌ %-10s %-4s  %s" % (label, desc, str(err)[:40]))
        fail.append((label, desc, err))

print()
print("=" * 74)
print("可用: %d / %d" % (len(ok), len(MALE_VOICES)))
print("=" * 74)
print()
for label, desc in [(l, d) for _, l, d in ok]:
    print("  ✅ %-10s %s" % (label, desc))

print()
print("输出:", OUT)
print("(完整台词「%s」)" % TEXTS[0][0])
