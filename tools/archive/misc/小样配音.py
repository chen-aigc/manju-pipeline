# -*- coding: utf-8 -*-
"""小样配音：Edge TTS 生成两句旁白"""
import sys
import os
import asyncio
import subprocess

sys.path.insert(0, r'D:\deepseek文件区\manju\src')
sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\deepseek文件区\manju\_小样素材'
os.makedirs(OUT, exist_ok=True)

FFMPEG = r'D:\deepseek文件区\manju\.venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'

# 旁白文案（女声，温柔叙事感）
LINES = [
    ("l1.mp3", "第三年冬，雪下了一整夜。", "zh-CN-XiaoxiaoNeural", "+0%"),
    ("l2.mp3", "她说好等他回来，就一直等到了天亮。", "zh-CN-XiaoxiaoNeural", "-5%"),
]


async def gen(text, voice, rate, out_path):
    import edge_tts
    comm = edge_tts.Communicate(text, voice, rate=rate)
    await comm.save(out_path)
    return out_path


def probe(path):
    r = subprocess.run([FFMPEG, '-i', path, '-hide_banner'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    for line in (r.stderr or '').splitlines():
        if 'Duration' in line:
            s = line.strip().split('Duration:')[1].split(',')[0].strip()
            h, m, sec = s.split(':')
            return float(h) * 3600 + float(m) * 60 + float(sec)
    return 0.0


if __name__ == '__main__':
    print('=' * 70)
    print('Edge TTS 配音')
    print('=' * 70)

    paths = []
    for fname, text, voice, rate in LINES:
        p = os.path.join(OUT, fname)
        try:
            asyncio.run(gen(text, voice, rate, p))
            d = probe(p)
            sz = round(os.path.getsize(p) / 1024)
            print('  %-10s %5.2fs  %4d KB  「%s」' % (fname, d, sz, text))
            paths.append(p)
        except Exception as e:
            print('  %s 失败: %r' % (fname, e))

    # 拼接
    if len(paths) == 2:
        lst = os.path.join(OUT, 'audio_concat.txt')
        with open(lst, 'w', encoding='utf-8') as f:
            for p in paths:
                f.write("file '%s'\n" % p.replace('\\', '/'))
        final = os.path.join(OUT, 'voice.mp3')
        cmd = [FFMPEG, '-y', '-f', 'concat', '-safe', '0', '-i', lst,
               '-c', 'copy', final]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode == 0 and os.path.exists(final):
            d = probe(final)
            print()
            print('✅ 合并配音: %s (%.2f 秒)' % (final, d))
        else:
            print('合并失败:', (r.stderr or '')[-300:])

    print()
    print('输出:', OUT)
