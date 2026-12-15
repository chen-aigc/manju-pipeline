# -*- coding: utf-8 -*-
"""测试火山语音：试多种认证组合，找出能用的。"""
import os
import base64
import json
import sys
import urllib.error
import urllib.request
import uuid

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

from manju import config

TOKEN = os.environ.get('VOLC_TTS_TOKEN', '')
ARK_KEY = getattr(config, 'ARK_API_KEY', '')

print("=" * 72)
print("火山语音认证测试")
print("=" * 72)
print()
print("Token:", TOKEN)
print("ARK Key:", (ARK_KEY[:10] + '...' + ARK_KEY[-4:]) if ARK_KEY else '<空>')
print()


def try_request(name, url, headers, payload, timeout=30):
    """尝试一次请求。"""
    print("-" * 72)
    print(name)
    print("  URL:", url)
    print("  Headers:", {k: (v[:20] + '...' if len(v) > 24 else v)
                         for k, v in headers.items()})
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
            headers=headers,
            method='POST')
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
        print("  ✅ 状态:", r.status, " 响应长度:", len(raw))
        print("  前 200 字节:", raw[:200])
        return True, raw
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')[:300]
        print("  ❌ HTTP", e.code, ":", body)
        return False, body
    except Exception as e:
        print("  ❌ 异常:", repr(e)[:200])
        return False, str(e)


# ================================================================
# 方案 1: v1 接口 + Bearer Token（旧版）
# ================================================================
payload_v1 = {
    "app": {
        "appid": "0",           # 先试 0
        "token": TOKEN,
        "cluster": "volcano_tts",
    },
    "user": {"uid": "manju"},
    "audio": {
        "voice_type": "zh_female_shuangkuaisisi_moon_bigtts",
        "encoding": "mp3",
        "speed_ratio": 1.0,
    },
    "request": {
        "reqid": str(uuid.uuid4()),
        "text": "疼就说。",
        "operation": "query",
    },
}

try_request(
    "方案1: v1 接口 + Bearer Token + appid=0",
    "https://openspeech.bytedance.com/api/v1/tts",
    {
        "Authorization": "Bearer;" + TOKEN,
        "Content-Type": "application/json",
    },
    payload_v1,
)

# ================================================================
# 方案 2: v1 接口 + Authorization: Bearer (标准格式)
# ================================================================
try_request(
    "方案2: v1 接口 + 标准 Bearer",
    "https://openspeech.bytedance.com/api/v1/tts",
    {
        "Authorization": "Bearer " + TOKEN,
        "Content-Type": "application/json",
    },
    payload_v1,
)

# ================================================================
# 方案 3: v3 接口 + X-Api-Key = Token
# ================================================================
payload_v3 = {
    "user": {"uid": "manju"},
    "req_params": {
        "text": "疼就说。",
        "speaker": "zh_female_shuangkuaisisi_moon_bigtts",
        "audio_params": {
            "format": "mp3",
            "sample_rate": 24000,
        },
    },
}

try_request(
    "方案3: v3 接口 + X-Api-Key=Token",
    "https://openspeech.bytedance.com/api/v3/tts/unidirectional",
    {
        "X-Api-Key": TOKEN,
        "X-Api-Resource-Id": "seed-tts-2.0",
        "Content-Type": "application/json",
    },
    payload_v3,
)

# ================================================================
# 方案 4: v3 接口 + X-Api-Key = ARK Key
# ================================================================
if ARK_KEY:
    try_request(
        "方案4: v3 接口 + X-Api-Key=ARK Key",
        "https://openspeech.bytedance.com/api/v3/tts/unidirectional",
        {
            "X-Api-Key": ARK_KEY,
            "X-Api-Resource-Id": "seed-tts-2.0",
            "Content-Type": "application/json",
        },
        payload_v3,
    )

# ================================================================
# 方案 5: 方舟 OpenAI 兼容 /audio/speech
# ================================================================
try_request(
    "方案5: 方舟 /audio/speech + Bearer ARK Key",
    "https://ark.cn-beijing.volces.com/api/v3/audio/speech",
    {
        "Authorization": "Bearer " + ARK_KEY,
        "Content-Type": "application/json",
    },
    {
        "model": "doubao-tts",
        "input": "疼就说。",
        "voice": "zh_female_shuangkuaisisi_moon_bigtts",
        "response_format": "mp3",
    },
)

print()
print("=" * 72)
print("测试完成")
print("=" * 72)
