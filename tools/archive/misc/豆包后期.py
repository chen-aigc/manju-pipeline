# -*- coding: utf-8 -*-
"""豆包视频后期：去水印 + 字幕 + 配音

水印位置：左上角约 (0, 0) 到 (28%, 12%)
策略：
    左上角用 delogo 滤镜做模糊遮盖
    （裁剪会损失构图，模糊对剧情画面影响最小）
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

# ===== 配音文案（15 秒，三段）=====
LINES = [
    ("v1.mp3", "第三年冬，雪下了一整夜。", 0.0, 3.5),
    ("v2.mp3", "院门外的人站了很久，还是没有抬手敲门。", 3.8, 8.5),
    ("v3.mp3", "他知道，只要敲开这扇门，就再也走不掉了。", 8.8, 14.5),
]

VOICE = "zh-CN-XiaoxiaoNeural"


async def gen_tts(text, out_path, rate="-4%"):
    import edge_tts
    comm = edge_tts.Communicate(text, VOICE, rate=rate)
    await comm.save(out_path)
    return out_path


def run_ffmpeg(args, tag):
    r = subprocess.run(args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    ok = r.returncode == 0
    if not ok:
        print('  %s 失败: %s' % (tag, (r.stderr or '')[-400:]))
    return ok


if __name__ == '__main__':
    print('=' * 70)
    print('豆包视频后期处理')
    print('=' * 70)

    # 1. 生成三段配音
    print('\n[1/3] 生成配音')
    for fname, text, start, end in LINES:
        p = os.path.join(OUT, fname)
        try:
            asyncio.run(gen_tts(text, p))
            print('  %s 「%s」' % (fname, text))
        except Exception as e:
            print('  %s 失败: %r' % (fname, e))

    # 2. 去水印 + 加字幕
    print('\n[2/3] 去水印 + 加字幕')
    # 水印在左上角，用 delogo 模糊遮盖
    # 720x1280，水印区域约 x=10~210, y=30~80
    delogo = "delogo=x=5:y=10:w=220:h=80:show=0"

    # 三段字幕
    subs = [
        ("第三年冬，雪下了一整夜", 0.3, 3.5),
        ("院门外的人站了很久，还是没有抬手敲门", 3.8, 8.5),
        ("他知道，只要敲开这扇门，就再也走不掉了", 8.8, 14.5),
    ]
    dt_list = []
    for txt, t0, t1 in subs:
        safe = txt.replace("'", "\u2019").replace(":", "\\:")
        dt_list.append(
            "drawtext=fontfile='%s':text='%s':fontcolor=white:fontsize=32:"
            "x=(w-text_w)/2:y=h-320:"
            "box=1:boxcolor=black@0.35:boxborderw=14:"
            "enable='between(t,%.1f,%.1f)'"
            % (FONT.replace('\\', '/').replace(':', '\\:'), safe, t0, t1)
        )

    vf = delogo + "," + ",".join(dt_list)
    no_wm = os.path.join(OUT, 'v_no_wm.mp4')
    ok = run_ffmpeg([
        FFMPEG, '-y', '-i', SRC,
        '-vf', vf,
        '-c:v', 'libx264', '-crf', '20', '-pix_fmt', 'yuv420p',
        '-c:a', 'copy',
        no_wm
    ], '去水印+字幕')
    if ok and os.path.exists(no_wm):
        print('  OK -> %s' % os.path.basename(no_wm))

    # 3. 混音（原音效降低 + 配音）
    print('\n[3/3] 混音')
    tts_files = [os.path.join(OUT, f) for f, _, _, _ in LINES]
    if all(os.path.exists(p) for p in tts_files) and os.path.exists(no_wm):
        # 用 adelay 让每段配音在正确时间出现
        inputs = ['-i', no_wm]
        for p in tts_files:
            inputs += ['-i', p]

        # 构建 filter：原音效降到 40%，配音叠加
        delays = [0, 3800, 8800]  # 毫秒
        fc_parts = ["[0:a]volume=0.40[bg]"]
        mix_inputs = "[bg]"
        for i, (p, d) in enumerate(zip(tts_files, delays), start=1):
            fc_parts.append("[%d:a]adelay=%d|%d,volume=1.6[v%d]" % (i, d, d, i))
            mix_inputs += "[v%d]" % i
        n_in = len(tts_files) + 1
        fc_parts.append("%samix=inputs=%d:duration=first:dropout_transition=0[out]"
                        % (mix_inputs, n_in))
        fc = ";".join(fc_parts)

        final = r'D:\deepseek文件区\manju\_豆包_雪夜序章_15秒.mp4'
        ok = run_ffmpeg([
            FFMPEG, '-y'] + inputs + [
            '-filter_complex', fc,
            '-map', '0:v', '-map', '[out]',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
            '-shortest', final
        ], '混音')
        if ok and os.path.exists(final):
            sz = round(os.path.getsize(final) / 1024)
            print()
            print('✅ 成品: %s (%d KB)' % (final, sz))
    else:
        print('  素材不全，跳过混音')

    print()
    print('输出目录:', OUT)
