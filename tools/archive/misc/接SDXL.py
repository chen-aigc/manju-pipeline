# -*- coding: utf-8 -*-
"""给 manju 接入 SDXL 支持（IMAGE_MODEL=sdxl 时启用）"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

CFG = r'D:\deepseek文件区\manju\src\manju\config.py'
IMG = r'D:\deepseek文件区\manju\src\manju\image_gen.py'
log = []


# ============ 1. config.py：加模型开关与 SDXL 尺寸 ============
c = io.open(CFG, encoding='utf-8').read()
c0 = c

if 'IMAGE_MODEL' not in c:
    anchor = 'IMAGE_DRAFT_W, IMAGE_DRAFT_H = 720, 1280'
    if anchor in c:
        c = c.replace(anchor,
'''# ---- 模型选择 ----
# sd15 : Counterfeit-V2.5，11 秒/张，细腻但构图服从弱
# sdxl : Animagine XL 4.0，26~32 秒/张，构图/特写/空镜强得多
#        必须用 --lowvram 启动 ComfyUI，否则加载时崩进程
IMAGE_MODEL = env("IMAGE_MODEL", "sd15")          # sd15 | sdxl
SDXL_CKPT = env("SDXL_CKPT", "animagine-xl-4.0.safetensors")
SDXL_DRAFT_W, SDXL_DRAFT_H = 768, 1344            # 9:16 附近，64 的倍数
SDXL_FINAL_W, SDXL_FINAL_H = 832, 1472
SDXL_STEPS = int(env("SDXL_STEPS", "26"))
SDXL_CFG = float(env("SDXL_CFG", "6.0"))

''' + anchor, 1)
        log.append('OK   config: 加 IMAGE_MODEL / SDXL 尺寸')
    else:
        log.append('SKIP config: 找不到锚点')
else:
    log.append('SKIP config: 已存在')

# image_gen_size() 支持 sdxl
if 'SDXL_DRAFT_W' in c and 'IMAGE_MODEL == "sdxl"' not in c:
    old = 'return IMAGE_GEN_SIZES.get(IMAGE_GEN_SIZE, (720, 1280))'
    new = ('if IMAGE_MODEL == "sdxl":\n'
           '        return (SDXL_FINAL_W, SDXL_FINAL_H) if IMAGE_GEN_SIZE == "final" else (SDXL_DRAFT_W, SDXL_DRAFT_H)\n'
           '    return IMAGE_GEN_SIZES.get(IMAGE_GEN_SIZE, (720, 1280))')
    if old in c:
        c = c.replace(old, new, 1)
        log.append('OK   config: image_gen_size 支持 sdxl')

if c != c0:
    io.open(CFG, 'w', encoding='utf-8').write(c)


# ============ 2. image_gen.py：SDXL 工作流 + 提示词适配 ============
t = io.open(IMG, encoding='utf-8').read()
t0 = t

# 2.1 新增 SDXL 工作流构造器（插在 find_nodes 之前）
if 'def build_sdxl_workflow' not in t:
    anchor = 'def find_nodes(workflow, class_type):'
    sdxl_fn = '''def build_sdxl_workflow(ckpt=None):
    """SDXL 工作流（代码内构造，不依赖 assets 里的 json）。

    与 SD1.5 的差别：
      · 不挂 hanfuSong LoRA（那是 SD1.5 的，SDXL 用不了）
      · 不挂 IP-Adapter（ip-adapter_sd15.bin 同样是 SD1.5 专用）
      · 尺寸 768×1344（9:16 附近，64 的倍数）
    """
    ckpt = ckpt or getattr(config, "SDXL_CKPT", "animagine-xl-4.0.safetensors")
    steps = int(getattr(config, "SDXL_STEPS", 26))
    cfg = float(getattr(config, "SDXL_CFG", 6.0))
    w, h = config.image_gen_size()
    return {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": 123456789, "steps": steps, "cfg": cfg,
                         "sampler_name": "dpmpp_2m", "scheduler": "karras",
                         "denoise": 1.0, "model": ["4", 0],
                         "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "manju_xl", "images": ["8", 0]}},
    }


'''
    if anchor in t:
        t = t.replace(anchor, sdxl_fn + anchor, 1)
        log.append('OK   image_gen: 新增 build_sdxl_workflow')
    else:
        log.append('SKIP image_gen: 找不到 find_nodes 锚点')
else:
    log.append('SKIP image_gen: build_sdxl_workflow 已存在')

# 2.2 generate_one 选择工作流
old_pick = '''    if workflow is not None:
        wf = workflow
    elif use_ref and has_reference():'''
new_pick = '''    if workflow is not None:
        wf = workflow
    elif getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        # SDXL：IP-Adapter / LoRA 都是 SD1.5 专用，这里一律不走参考图
        wf = build_sdxl_workflow()
    elif use_ref and has_reference():'''
if old_pick in t:
    t = t.replace(old_pick, new_pick, 1)
    log.append('OK   image_gen: generate_one 选择 SDXL 工作流')
else:
    log.append('SKIP image_gen: generate_one 锚点未命中')

# 2.3 提示词长度：SDXL 双编码器可放宽到 75 词
old_max = 'MAX_WORDS = 62      # 约 60 token，留出安全余量（CLIP 上限 77）'
new_max = '''MAX_WORDS = 62      # 约 60 token，留出安全余量（CLIP 上限 77）


def _max_words():
    """SDXL 有两个文本编码器，可以放宽到 75 词；SD1.5 仍是 62。"""
    if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        return 75
    return MAX_WORDS'''
if old_max in t:
    t = t.replace(old_max, new_max, 1)
    log.append('OK   image_gen: 新增 _max_words()')
else:
    log.append('SKIP image_gen: MAX_WORDS 锚点未命中')

# 用 _max_words() 替换裁剪处的常量
t = t.replace('if _acc + _w <= MAX_WORDS:', 'if _acc + _w <= _max_words():')
t = t.replace('if len(words) > MAX_WORDS:\n        positive = " ".join(words[:MAX_WORDS]).rstrip(",")',
              'if len(words) > _max_words():\n        positive = " ".join(words[:_max_words()]).rstrip(",")')

# 2.4 SDXL 负面词：加人数约束（SDXL 爱多画人）
old_neg = '''    # ⑤ 质量与画风
    _neg_items.append((5, "photo, photorealistic, 3d, watermark, text, signature, "'''
new_neg = '''    # ④.5 SDXL 特别爱多画人，必须显式压
    if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        _neg_items.append((4, "extra person, three people, crowd, "
                              "extra figures in background"))

    # ⑤ 质量与画风
    _neg_items.append((5, "photo, photorealistic, 3d, watermark, text, signature, "'''
if old_neg in t:
    t = t.replace(old_neg, new_neg, 1)
    log.append('OK   image_gen: SDXL 负面加人数约束')
else:
    log.append('SKIP image_gen: 负面锚点未命中')

if t != t0:
    io.open(IMG, 'w', encoding='utf-8').write(t)

print('改动结果：')
for l in log:
    print(' ', l)

print()
print('验证：')
import importlib
sys.path.insert(0, r'D:\deepseek文件区\manju\src')
for m in ('manju.config', 'manju.image_gen'):
    if m in sys.modules:
        del sys.modules[m]
import manju.config as cfg2
import manju.image_gen as ig
print('  IMAGE_MODEL =', cfg2.IMAGE_MODEL)
print('  SDXL_CKPT   =', getattr(cfg2, 'SDXL_CKPT', '-'))
print('  尺寸(sd15)  =', cfg2.image_gen_size())
print('  build_sdxl_workflow 存在:', hasattr(ig, 'build_sdxl_workflow'))
