# -*- coding: utf-8 -*-
"""给新建任务表单加「空跑测试」开关。

为什么加：
    用户想验证流程跑不跑得通，但真跑一集要花几块钱（40 镜出图约 ¥8）。
    勾上这个开关就用 mock 系插件：剧本是假的、出图是本地占位图、
    配音是静音、视频跳过、背景音乐不加 —— 整个过程零 API 调用，¥0。

    代价是产出不能看，只能验证「流程通不通」。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views\job.js")
t = P.read_text(encoding="utf-8")
n = 0


def rep(old, new, label):
    global t, n
    if old not in t:
        print("  ❌ %s" % label)
        return
    t = t.replace(old, new, 1)
    n += 1
    print("  ✅ %s" % label)


# ---------- 1. state 加空跑标志 ----------
rep("""      target_shots: 40,
      topic: '',
    },""",
    """      target_shots: 40,
      topic: '',
      dry_run: false,   // 空跑：用 mock 插件，不调任何付费接口
    },""",
    "state 加 dry_run")

# ---------- 2. 表单加复选框 ----------
rep("""    // 成本粗估：只给出图的钱，视频和配音按实际用量另算
    const hint = el('span', { class: 'muted', style: { fontSize: '12px' } }, '');""",
    """    // 空跑开关：勾上就用 mock 插件，全程零 API 调用
    const dry = el('input', {
      type: 'checkbox',
      checked: f.dry_run,
      onchange: (e) => { f.dry_run = !!e.target.checked; },
    });
    const dryLabel = el('label', {
      style: {
        display: 'flex', gap: '6px', alignItems: 'center',
        fontSize: '13px', userSelect: 'none', cursor: 'pointer',
      },
    }, [dry, '空跑测试（用假数据跑一遍流程，不花钱，产出不能看）']);

    // 成本粗估：只给出图的钱，视频和配音按实际用量另算
    const hint = el('span', { class: 'muted', style: { fontSize: '12px' } }, '');""",
    "表单加空跑复选框")

# ---------- 3. 布局里插入复选框 ----------
rep("""      topic,
      el('div', {
        style: {
          display: 'flex', gap: '12px', alignItems: 'center', marginTop: '10px',
        },
      }, [btn, hint]),""",
    """      topic,
      el('div', { style: { marginTop: '8px' } }, [dryLabel]),
      el('div', {
        style: {
          display: 'flex', gap: '12px', alignItems: 'center', marginTop: '10px',
        },
      }, [btn, hint]),""",
    "布局插入复选框")

# ---------- 4. 提交时带上 providers ----------
rep("""      if (f.topic && f.topic.trim()) body.topic = f.topic.trim();""",
    """      if (f.topic && f.topic.trim()) body.topic = f.topic.trim();

      // 空跑：全部换成 mock 系插件。视频用 null（跳过），
      // 背景音乐用 none（不加）—— 这样整个流程不会碰任何付费接口。
      if (f.dry_run) {
        body.providers = {
          script: 'mock',
          image: 'placeholder',
          video: 'null',
          tts: 'mock',
          bgm: 'none',
          edit: 'rhythm',
        };
      }""",
    "提交带 mock providers")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)
