# -*- coding: utf-8 -*-
"""补齐缺失的 19 句配音（用 ark，音色和原有的一致）。

背景：
    一次「空跑测试」误用了真实项目名，把 40 镜的真实配音覆盖成了静音。
    从备份恢复了 14 句（镜 1-21），还剩 19 句（镜 22-40）是静音或缺失。

    火山账户充值后已验证 ark TTS 可用（¥0.0032/句），
    所以用 ark 补这 19 句 —— 音色和前面 14 句完全一致（同一套火山音色 ID）。

成本：19 × 0.0032 ≈ ¥0.06
"""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

from manju import config, tts as tts_mod                    # noqa: E402
from manju.plugins.tts.ark import ArkTTS                    # noqa: E402
from manju.video import ffmpeg_path                          # noqa: E402
from manju.memory import Memory                       # noqa: E402

CH = Path(r"projects\断剑月白\chapter_001")
TODO = Path("_todo_tts.json")

if not TODO.exists():
    print("❌ 没有 _todo_tts.json")
    sys.exit(1)

todo = json.loads(TODO.read_text(encoding="utf-8"))
print("=" * 66)
print("补配音：%d 句（ark，¥0.0032/句）" % len(todo))
print("=" * 66)

# 加载项目记忆（角色音色可能配在里面）
memory = None
try:
    memory = Memory(CH.parent / "memory.json")
    print("  项目记忆已加载")
except Exception as exc:  # noqa: BLE001
    print("  项目记忆加载失败（不影响，用 VOICE_MAP 兜底）：%r" % exc)

ok_n = 0
fail = []
total_cost = 0.0
t0 = time.time()

for i, item in enumerate(todo, 1):
    idx = item["idx"]
    seq = item["seq"]
    role = item["role"]
    text = item["text"]
    emo = item.get("emotion") or "平静"

    out = CH / "audio" / ("s%02d_%02d.mp3" % (idx, seq))

    # 音色：和 pipeline 里同样的取法
    voice = tts_mod.voice_for(role, memory, fallback_role="旁白")
    rate, pitch = tts_mod.emotion_params(emo)

    print("  [%2d/%d] 镜%02d-%02d %-4s %r" % (i, len(todo), idx, seq, role,
                                              text[:20]), end="")

    try:
        inst = ArkTTS({"out_path": str(out)})
        r = inst.synthesize(text, voice, rate=rate, pitch=pitch)
        cost = float(getattr(r.cost, "yuan", 0) or 0)
        total_cost += cost
        # 验证：文件存在、大小合理
        if out.exists() and out.stat().st_size > 1000:
            ok_n += 1
            print("  ✅ %d KB  %.4f元" % (out.stat().st_size // 1024, cost))
        else:
            fail.append((idx, seq, "输出太小"))
            print("  ❌ 输出异常")
    except Exception as exc:  # noqa: BLE001
        fail.append((idx, seq, repr(exc)[:120]))
        print("  ❌ %r" % (str(exc)[:80],))

dt = time.time() - t0
print()
print("=" * 66)
print("结果")
print("=" * 66)
print("  成功: %d / %d" % (ok_n, len(todo)))
print("  失败: %d" % len(fail))
for idx, seq, why in fail:
    print("    镜%02d-%02d  %s" % (idx, seq, why))
print("  耗时: %.1f 秒" % dt)
print("  本次花费: ¥%.4f" % total_cost)
