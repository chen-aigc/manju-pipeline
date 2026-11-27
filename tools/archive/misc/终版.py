# -*- coding: utf-8 -*-
"""终版：用已裁好且 SAR 正确的视频，加字幕+配音+混音"""
import sys
import os
import subprocess

sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\deepseek文件区\manju\_豆包_后期'
FFMPEG = r'D:\deepseek文件区\manju\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
FONT = r'C:\Windows\Fonts\msyh.ttc'
V_SRC = os.path.join(OUT, 'v3_sar.mp4')

SUBS = [
    ("第三年冬，雪下了一整夜", 0.3, 3.5),
    ("院门外的人站了很久，还是没有抬手敲门", 3.8, 8.5),
    ("他知道，只要敲开这扇门，就再也走不掉了", 8.8, 14.5),
]
TTS = [(os.path.join(OUT, 'v1.mp3'), 0),
       (os.path.join(OUT, 'v2.mp3'), 3800),
       (os.path.join(OUT, 'v3.mp3'), 8800)]


def ff(args, tag):
    r = subprocess.run(args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print('  %s 失败: %s' % (tag, (r.stderr or '')[-400:]))
        return False
    return True


if __name__ == '__main__':
    print('=' * 70)
    print('终版制作')
    print('=' * 70)

    # 1. 加字幕
    print('\n[1/2] 加字幕')
    dt = []
    for txt, t0, t1 in SUBS:
        safe = txt.replace("'", "\u2019").replace(":", "\\:")
        dt.append(
            "drawtext=fontfile='%s':text='%s':fontcolor=white:fontsize=32:"
            "x=(w-text_w)/2:y=h-300:"
            "box=1:boxcolor=black@0.38:boxborderw=16:"
            "enable='between(t,%.1f,%.1f)'"
            % (FONT.replace('\\', '/').replace(':', '\\:'), safe, t0, t1)
        )
    v_sub = os.path.join(OUT, 'v_final_sub.mp4')
    if ff([FFMPEG, '-y', '-i', V_SRC, '-vf', ",".join(dt),
           '-c:v', 'libx264', '-crf', '19', '-pix_fmt', 'yuv420p',
           '-c:a', 'copy', v_sub], '字幕'):
        print('  OK')

    # 2. 混音
    print('\n[2/2] 混音')
    inputs = ['-i', v_sub]
    for p, _ in TTS:
        inputs += ['-i', p]
    fc = ["[0:a]volume=0.38[bg]"]
    mix = "[bg]"
    for i, (p, d) in enumerate(TTS, start=1):
        fc.append("[%d:a]adelay=%d|%d,volume=1.8[v%d]" % (i, d, d, i))
        mix += "[v%d]" % i
    fc.append("%samix=inputs=%d:duration=first:dropout_transition=0[out]"
              % (mix, len(TTS) + 1))

    final = r'D:\deepseek文件区\manju\雪夜序章_15秒_终版.mp4'
    if ff([FFMPEG, '-y'] + inputs + [
            '-filter_complex', ";".join(fc),
            '-map', '0:v', '-map', '[out]',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
            '-shortest', final], '混音'):
        print()
        print('✅ 终版: %s (%d KB)' % (final, round(os.path.getsize(final) / 1024)))
