# -*- coding: utf-8 -*-
"""修正 VOICE_MAP：加月白，并改用豆包音色名。"""
import io
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\config.py'
t = io.open(P, encoding='utf-8').read()

# 找 VOICE_MAP 定义
m = re.search(r'VOICE_MAP\s*=\s*\{[^}]*\}', t, re.S)
if not m:
    print("❌ 找不到 VOICE_MAP")
    sys.exit(1)

print("=== 当前 VOICE_MAP ===")
print(m.group(0))
print()

NEW_MAP = '''VOICE_MAP = {
    # ---- 本剧角色 ----
    "林越": "zh_male_shaonianzixin_uranus_bigtts",
    "月白": "zh_female_tianmeixiaoyuan_uranus_bigtts",
    "旁白": "zh_male_yuanboxiaoshu_uranus_bigtts",
    # ---- 通用角色类型 ----
    "男主": "zh_male_yangguangqingnian_uranus_bigtts",
    "女主": "zh_female_shuangkuaisisi_uranus_bigtts",
    "反派": "zh_male_beijingxiaoye_uranus_bigtts",
    "老者": "zh_male_yuanboxiaoshu_uranus_bigtts",
    "少年": "zh_male_shaonianzixin_uranus_bigtts",
    "少女": "zh_female_tianmeixiaoyuan_uranus_bigtts",
    "将军": "zh_male_yuanboxiaoshu_uranus_bigtts",
    "系统": "zh_female_gaolengyujie_uranus_bigtts",
    "家丁甲": "zh_male_yangguangqingnian_uranus_bigtts",
    "林越妻子": "zh_female_tianmeixiaoyuan_uranus_bigtts",
}'''

t = t[:m.start()] + NEW_MAP + t[m.end():]

# DEFAULT_VOICE 也改成豆包
t = re.sub(r'DEFAULT_VOICE\s*=\s*["\'][^"\']*["\']',
           'DEFAULT_VOICE = "zh_male_yuanboxiaoshu_uranus_bigtts"',
           t, count=1)

io.open(P, 'w', encoding='utf-8').write(t)
print("✅ VOICE_MAP 已更新")
print()

import py_compile

try:
    py_compile.compile(P, doraise=True)
    print("✅ 语法通过")
except Exception as e:
    print("❌", e)

# 验证
import importlib

sys.path.insert(0, r'D:\deepseek文件区\manju\src')

import manju.config as cfg
importlib.reload(cfg)

print()
print("=== 新 VOICE_MAP ===")
for k, v in cfg.VOICE_MAP.items():
    print("  %-10s → %s" % (k, v))
print()
print("DEFAULT_VOICE:", cfg.DEFAULT_VOICE)
