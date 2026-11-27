# -*- coding: utf-8 -*-
"""豆包3 后期：10 秒版

- 裁顶 8% 去水印
- 留白式字幕
- 男声独白
"""
import sys
import os
import subprocess
import asyncio

sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\deepseek文件区\manju\_豆包3_后期'
os.makedirs(OUT, exist_ok=True)

FFMPEG = r'D:\deepseek文件区\manju\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
FONT = r'C:\Windows\Fonts\msyh.ttc'
SRC = r'C:\Users\ASUS\Desktop\豆包3.mp4'

# 男声：云希（更低沉）
VOICE = "zh-CN-YunxiNeural"

# 配音：(文件, 文案, 延迟 ms, 语速)
LINES = [
    ("m1.mp3", "他回来了。", 3000, "-8%"),
    ("m2.mp3", "在雪里，站了很久。", 5500, "-8%"),
    ("m3.mp3", "手，抬起来，又放下了。", 7800, "-10%"),
]

# 字幕：(文本, 开始, 结束)
SUBS = [
    ("三年", 0.5, 2.8),
    ("他回来了", 3.0, 5.5),
    ("在雪里，站了很久", 5.5, 7.8),
    ("手，抬起来，又放下了", 7.8, 9.9),
]


def ff(args, tag):
    r = subprocess.run(args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print('  %s 失败: %s' % (tag, (r.stderr or '')[-400:]))
        return False
    return True


if __name__ == '__main__':
    print('=' * 70)
    print('豆包3 后期（10 秒版）')
    print('=' * 70)

    # 1. 生成男声配音
    print('\n[1/3] 男声配音')
    import edge_tts
    for fname, text, delay, rate in LINES:
        p = os.path.join(OUT, fname)
        try:
            asyncio.run(edge_tts.Communicate(text, VOICE, rate=rate).save(p))
            print('  %-8s 「%s」' % (fname, text))
        except Exception as e:
            print('  %s 失败: %r' % (fname, e))

    # 2. 裁顶 + 字幕
    print('\n[2/3] 裁顶去水印 + 字幕')
    vf = "crop=iw:ih*0.92:0:ih*0.08,scale=720:1280,setsar=1"
    dt = []
    for txt, t0, t1 in SUBS:
        safe = txt.replace("'", "\u2019").replace(":", "\\:")
        # "三年" 用大一点、居中一点，像片头标题
        if txt == "三年":
            dt.append(
                "drawtext=fontfile='%s':text='%s':fontcolor=white:fontsize=64:"
                "x=(w-text_w)/2:y=h*0.72:alpha='if(lt(t,%.1f),(t-%.1f)/0.8,"
                "if(lt(t,%.1f),1,(%.1f-t)/0.6))'"
                % (FONT.replace('\\', '/').replace(':', '\\:'), safe,
                   t0 + 0.8, t0, t1 - 0.6, t1)
            )
        else:
            dt.append(
                "drawtext=fontfile='%s':text='%s':fontcolor=white:fontsize=40:"
                "x=(w-text_w)/2:y=h-300:"
                "box=1:boxcolor=black@0.32:boxborderw=16:"
                "enable='between(t,%.1f,%.1f)'"
                % (FONT.replace('\\', '/').replace(':', '\\:'), safe, t0, t1)
            )

    v_sub = os.path.join(OUT, 'v_sub.mp4')
    if ff([FFMPEG, '-y', '-i', SRC, '-vf', vf + "," + ",".join(dt),
           '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p',
           '-c:a', 'copy', v_sub], '字幕'):
        print('  OK')

    # 3. 混音
    print('\n[3/3] 混音')
    tts = [(os.path.join(OUT, f), d) for f, _, d, _ in LINES]
    inputs = ['-i', v_sub]
    for p, _ in tts:
        inputs += ['-i', p]

    fc = ["[0:a]volume=0.35[bg]"]
    mix = "[bg]"
    for i, (p, d) in enumerate(tts, start=1):
        # 男声音量稍高，但要留空间感
        fc.append("[%d:a]adelay=%d|%d,volume=1.6,areverb=0.15[v%d]"
                  % (i, d, d, i) if False else
                  "[%d:a]adelay=%d|%d,volume=1.6[v%d]" % (i, d, d, i))
        mix += "[v%d]" % i
    fc.append("%samix=inputs=%d:duration=first:dropout_transition=0[out]"
              % (mix, len(tts) + 1))

    final = r'D:\deepseek文件区\manju\雪夜·门前_10秒.mp4'
    if ff([FFMPEG, '-y'] + inputs + [
            '-filter_complex', ";".join(fc),
            '-map', '0:v', '-map', '[out]',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
            '-shortest', final], '混音'):
        print()
        print('✅ 成品: %s (%d KB)' % (final, round(os.path.getsize(final) / 1024)))
