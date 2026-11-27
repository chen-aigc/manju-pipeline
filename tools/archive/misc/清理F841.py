# -*- coding: utf-8 -*-
"""清理 F841（未使用变量）：1 处真改进 + 7 处死代码。

default_role（pipeline.py）是重点：
    算出「这一镜第一个角色」却没用上，导致「解析不出角色名」的台词
    一律用旁白音色 —— 明明林越在说话，出来的却是旁白的嗓音。
    改成把 default_role 当 fallback。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju\src\manju")
n_ok = 0


def rep(rel, old, new, label):
    global n_ok
    p = ROOT / rel
    t = p.read_text(encoding="utf-8")
    if old not in t:
        print("  ❌ %s —— 没匹配到" % label)
        return
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    n_ok += 1
    print("  ✅ %s" % label)


# ---------- 1. default_role：真改进 ----------
rep("pipeline.py",
    '''        for k, (role, text, emo) in enumerate(lines):
            # 音色：旁白固定用旁白音色，角色用角色音色
            if role and role != "旁白":
                voice = tts.voice_for(role, project.memory, fallback_role="旁白")
            else:
                voice = tts.voice_for("旁白", project.memory, fallback_role="旁白")''',
    '''        for k, (role, text, emo) in enumerate(lines):
            # 音色：旁白固定用旁白音色，角色用角色音色
            if role and role != "旁白":
                voice = tts.voice_for(role, project.memory, fallback_role="旁白")
            else:
                # 解析不出角色名时，用这一镜第一个出场角色的音色，
                # 而不是一律当旁白 —— 否则「林越说的话」会用旁白的嗓音。
                # default_role 在 roles 为空时就是「旁白」，行为与原来一致。
                voice = tts.voice_for(default_role, project.memory,
                                      fallback_role="旁白")''',
    "default_role 用上（配音音色 fallback）")

# ---------- 2. 删死代码 ----------
rep("core/game/info.py",
    '''    wolves = [p for p in game.players.values()
              if p.role is Role.WEREWOLF]
    alive_wolves = [p for p in wolves if p.alive]
    return {''',
    '''    wolves = [p for p in game.players.values()
              if p.role is Role.WEREWOLF]
    return {''',
    "game/info.py 删 alive_wolves（算了没用）")

rep("plugins/radio/simple.py",
    '''        t0 = time.time()
        seg_files = []''',
    '''        seg_files = []''',
    "radio/simple.py 删 t0（计时没用上）")

rep("subtitles.py",
    '''    W, H = config.VIDEO_W, config.VIDEO_H

    # 字体文件优先指定''',
    '''    # 字体文件优先指定''',
    "subtitles.py 删 W, H（位置写死了）")

rep("subtitles.py",
    '''        if not text.strip():
            continue
        e = _esc(text)
        parts = [''',
    '''        if not text.strip():
            continue
        parts = [''',
    "subtitles.py 删 e（下面重新 _esc 了）")

rep("web/server.py",
    '''    kling_by_res = {"720p": 0.60, "1080p": 0.80, "4k": 3.00}
    kling_min_sec = 5.0
    # 可灵最短 5 秒''',
    '''    kling_by_res = {"720p": 0.60, "1080p": 0.80, "4k": 3.00}
    # 可灵最短 5 秒''',
    "server.py 删 kling_min_sec（下面用了 min_sec）")

rep("web/server.py",
    '''    cost_si = 0          # 用整数丝累计，避免浮点误差
    recent = []

    if PROJECTS.exists():''',
    '''    cost_si = 0          # 用整数丝累计，避免浮点误差

    if PROJECTS.exists():''',
    "server.py 删 recent（没用上）")

print()
print("共改 %d 处" % n_ok)

# 复查
import subprocess
r = subprocess.run([sys.executable, "-m", "ruff", "check", str(ROOT),
                    "--select", "F841", "--output-format", "concise"],
                   capture_output=True, text=True, encoding="utf-8",
                   errors="replace")
print()
print("=== 复查 F841 ===")
out = (r.stdout or "").strip()
print("  " + (out if out else "✅ 清零"))
