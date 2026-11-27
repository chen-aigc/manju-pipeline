# -*- coding: utf-8 -*-
"""去水印 v2：裁掉顶部 8%

上一版用 delogo 模糊覆盖，水印会移动所以盖不住。
这次直接裁掉顶部，画面损失很小（顶部是瓦顶/天空）。
"""
import sys
import os
import subprocess
import asyncio

sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\deepseek文件区\manju\_豆包_后期'
os.makedirs(OUT, exist_ok=True)

FFMPEG = r'D:\deepseek文件区\manju\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
FONT = r'C:\Windows\Fonts\msyh.ttc'
SRC = r'C:\Users\ASUS\Desktop\豆包2.mp4'

LINES = [
    ("v1.mp3", "第三年冬，雪下了一整夜。", 0),
    ("v2.mp3", "院门外的人站了很久，还是没有抬手敲门。", 3800),
    ("v3.mp3", "他知道，只要敲开这扇门，就再也走不掉了。", 8800),
]

SUBS = [
    ("第三年冬，雪下了一整夜", 0.3, 3.5),
    ("院门外的人站了很久，还是没有抬手敲门", 3.8, 8.5),
    ("他知道，只要敲开这扇门，就再也走不掉了", 8.8, 14.5),
]


def run_ffmpeg(args, tag):
    r = subprocess.run(args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    ok = r.returncode == 0
    if not ok:
        print('  %s 失败: %s' % (tag, (r.stderr or '')[-400:]))
    return ok


if __name__ == '__main__':
    print('=' * 70)
    print('去水印 v2：裁掉顶部 8%')
    print('=' * 70)

    # 1. 生成配音
    print('\n[1/3] 配音')
    for fname, text, delay in LINES:
        p = os.path.join(OUT, fname)
        if not os.path.exists(p):
            import edge_tts
            asyncio.run(edge_tts.Communicate(text, "zh-CN-XiaoxiaoNeural",
                                             rate="-4%").save(p))
        print('  %s OK' % fname)

    # 2. 裁顶 8% + 字幕
    print('\n[2/3] 裁顶 + 字幕')
    # crop=iw:ih*0.92:0:ih*0.08  → 裁掉顶部 8%
    # 然后放大回 720x1280
    crop = "crop=iw:ih*0.92:0:ih*0.08,scale=720:1280"

    dt_list = []
    for txt, t0, t1 in SUBS:
        safe = txt.replace("'", "\u2019").replace(":", "\\:")
        dt_list.append(
            "drawtext=fontfile='%s':text='%s':fontcolor=white:fontsize=32:"
            "x=(w-text_w)/2:y=h-320:"
            "box=1:boxcolor=black@0.35:boxborderw=14:"
            "enable='between(t,%.1f,%.1f)'"
            % (FONT.replace('\\', '/').replace(':', '\\:'), safe, t0, t1)
        )

    vf = crop + "," + ",".join(dt_list)
    v_ok = os.path.join(OUT, 'v2_clean.mp4')
    ok = run_ffmpeg([
        FFMPEG, '-y', '-i', SRC,
        '-vf', vf,
        '-c:v', 'libx264', '-crf', '19', '-pix_fmt', 'yuv420p',
        '-c:a', 'copy',
        v_ok
    ], '裁顶+字幕')
    if ok:
        print('  OK: %s' % os.path.basename(v_ok))

    # 3. 混音
    print('\n[3/3] 混音')
    tts = [os.path.join(OUT, f) for f, _, _ in LINES]
    delays = [d for _, _, d in LINES]
    if all(os.path.exists(p) for p in tts) and os.path.exists(v_ok):
        inputs = ['-i', v_ok]
        for p in tts:
            inputs += ['-i', p]
        fc = ["[0:a]volume=0.40[bg]"]
        mix = "[bg]"
        for i, (p, d) in enumerate(zip(tts, delays), start=1):
            fc.append("[%d:a]adelay=%d|%d,volume=1.7[v%d]" % (i, d, d, i))
            mix += "[v%d]" % i
        fc.append("%samix=inputs=%d:duration=first:dropout_transition=0[out]"
                  % (mix, len(tts) + 1))
        final = r'D:\deepseek文件区\manju\_雪夜序章_15秒_终版.mp4'
        ok = run_ffmpeg([
            FFMPEG, '-y'] + inputs + [
            '-filter_complex', ";".join(fc),
            '-map', '0:v', '-map', '[out]',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
            '-shortest', final
        ], '混音')
        if ok and os.path.exists(final):
            print()
            print('✅ 成品: %s (%d KB)' % (final, round(os.path.getsize(final)/1024)))

    print()
    print('输出:', OUT)
