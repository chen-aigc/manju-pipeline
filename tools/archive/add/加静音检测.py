# -*- coding: utf-8 -*-
"""给音频校验加「静音检测」。

问题：
    validate_media 只检查「有音频流 + 时长 > 0 + 体积够」。
    静音文件这三条全满足，所以校验通过 —— 于是编排器认为
    「这个镜头的配音已经好了」，直接复用，永远不重新生成。

    这次空跑事故里，40 镜配音被覆盖成静音之后，
    就算重新跑任务也不会自愈，原因就在这里。

修法：
    validate_audio 加一个 check_silence 参数。
    打开时额外用 ffmpeg 的 volumedetect 测平均音量，
    低于 -60 dB 判定为静音 → 校验不通过 → 编排器会重新生成。

    默认关闭（保持原来行为和速度），
    编排器在「判断能否复用」时显式打开。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\core\integrity.py")
t = P.read_text(encoding="utf-8")
n = 0

# ---------- 1. 加音量探测函数 ----------
ANCHOR = "def validate_audio(path, deep=False):"
HELPER = '''# 低于这个音量就认定是静音（人声正常在 -30 ~ -15 dB）
SILENT_DB = -60.0


def mean_volume_db(path, timeout=30):
    """返回平均音量（dB）。探测失败返回 None。"""
    import re
    try:
        r = subprocess.run(
            [_ffmpeg(), "-i", str(path), "-af", "volumedetect",
             "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout)
        m = re.search(r"mean_volume:\\s*(-?[\\d.]+) dB", r.stderr or "")
        return float(m.group(1)) if m else None
    except Exception:  # noqa: BLE001
        return None


def is_silent_audio(path):
    """音频是不是静音（有音频流但没声音）。"""
    v = mean_volume_db(path)
    if v is None:
        return False          # 探测不了就当它不是静音，别误判
    return v < SILENT_DB


def validate_audio(path, deep=False):'''

if "def mean_volume_db" in t:
    print("  ⏭ 已存在")
elif ANCHOR in t:
    t = t.replace(ANCHOR, HELPER, 1)
    n += 1
    print("  ✅ 加 mean_volume_db / is_silent_audio")
else:
    print("  ❌ 没找到 validate_audio")

# ---------- 2. validate_audio 加参数 ----------
OLD2 = '''def validate_audio(path, deep=False):
    return validate_media(path, MIN_AUDIO_BYTES, has_video=False, deep=deep)'''
NEW2 = '''def validate_audio(path, deep=False, check_silence=False):
    """校验音频文件能否复用。

    check_silence=True 时额外检查是否静音 ——
    静音文件在「有没有音频流」这一层是合法的，
    不复用检查的话，一次误覆盖就永远不会自动修好。
    """
    ok, why = validate_media(path, MIN_AUDIO_BYTES, has_video=False, deep=deep)
    if not ok:
        return ok, why
    if check_silence and is_silent_audio(path):
        return False, "音频是静音（可能被空跑覆盖过）"
    return True, ""'''
if OLD2 in t:
    t = t.replace(OLD2, NEW2, 1)
    n += 1
    print("  ✅ validate_audio 加 check_silence")
else:
    print("  ⚠️ validate_audio 体没匹配到")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)
