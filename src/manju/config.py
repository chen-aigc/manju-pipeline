# -*- coding: utf-8 -*-
"""全局配置中心。

## 优先级

    环境变量（已有） > .env 文件 > 代码里的默认值

`_load_env()` 用 `os.environ.setdefault()` 注入，所以：
    · 命令行 `$env:SCRIPT_PROVIDER="mock"` 会盖过 .env
    · 测试脚本可以临时改环境变量，不动 .env
    · 没配的项走代码默认值

## 分组（按改的频率）

    · 路径类        ROOT / PROJECTS_DIR / ASSETS_DIR
    · 插件选择      SCRIPT_PROVIDER / IMAGE_PROVIDER / VIDEO_PROVIDER / ...
    · 出图视频      IMAGE_GEN_SIZE / OUTPUT_RESOLUTION / 各模型名和价格
    · 成本控制      *_BUDGET / COST_ALERT / DAILY_COST_LIMIT_YUAN
    · 熔断          CIRCUIT_MAX_FAILS / CIRCUIT_MAX_COST_YUAN
    · HTTP 限流     HTTP_RATE_API / HTTP_RATE_HEALTH / HTTP_RATE_LOGIN
    · 多机上报      SPEND_REPORT_URL / SPEND_NODE_NAME / SPEND_REPORT_KEY
    · 备份          （在 core/backup.py 里，默认保留 7 份）
    · 调色          GRADE_STRENGTH（0 = 不调色，成片阶段能省 100 秒）

## 改配置的两种方式

1. **界面上改**（推荐）
   设置页 → 改 → 保存。会写回 `.env` 并热更新当前进程。
   只有 `server.py` 里 `EDITABLE` 白名单中的项能这么改。

2. **手工改 .env**
   改完重启服务。适合改不在白名单里的项（比如 SPEND_REPORT_KEY）。

## 注意

    · 有些配置改了要重启才生效（界面会提示）
    · 价格类配置（*_PRICE）改了会影响成本统计，历史数据不会自动重算
    · 密鑰类（*_KEY / *TOKEN）不该进版本库，`.env` 已在 .gitignore
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]      # D:\...\manju
PROJECTS_DIR = ROOT / "projects"
ASSETS_DIR = ROOT / "assets"


def _load_env():
    """读 .env 填进 os.environ（已存在的环境变量不覆盖）。

为什么自己写而不是用 python-dotenv：
    只有一个场景（本地开发读 .env），引依赖不值当；
    另外生产环境是靠真实环境变量注入的，读不到 .env 也不该报错。"""
    p = ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()


def env(key, default=""):
    """读一个配置项，带默认值。

        优先级：环境变量 > .env > 传入的默认值。
        数值型会自动转成 int / float（看 default 的类型）。

    Args:
        key:     配置名
        default: 默认值（也用来决定类型）
    """
    return os.environ.get(key, default) or default


# ---------------- 大模型（OpenAI 兼容协议）----------------
LLM_BASE_URL = env("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = env("LLM_MODEL", "deepseek-chat")
LLM_API_KEY = env("LLM_API_KEY", "")
LLM_TIMEOUT = int(env("LLM_TIMEOUT", "90"))
LLM_MAX_TOKENS = int(env("LLM_MAX_TOKENS", "4000"))

# ---------------- 语音 ----------------
# 角色 → edge-tts 音色。未登记的角色走 DEFAULT_VOICE
VOICE_MAP = {
    # ---- 本剧角色 ----
    "林越": "zh_male_qingshuangnanda_uranus_bigtts",
    "月白": "zh_female_tianmeixiaoyuan_uranus_bigtts",
    "旁白": "zh_male_yuanboxiaoshu_uranus_bigtts",
    # ---- 通用角色类型 ----
    "男主": "zh_male_yangguangqingnian_uranus_bigtts",
    "女主": "zh_female_shuangkuaisisi_uranus_bigtts",
    "反派": "zh_male_beijingxiaoye_uranus_bigtts",
    "老者": "zh_male_yuanboxiaoshu_uranus_bigtts",
    "少年": "zh_male_qingshuangnanda_uranus_bigtts",
    "少女": "zh_female_tianmeixiaoyuan_uranus_bigtts",
    "将军": "zh_male_yuanboxiaoshu_uranus_bigtts",
    "系统": "zh_female_gaolengyujie_uranus_bigtts",
    "家丁甲": "zh_male_yangguangqingnian_uranus_bigtts",
    "林越妻子": "zh_female_tianmeixiaoyuan_uranus_bigtts",
}

# 名字里带这些字，按男性音色
MALE_HINTS = ("爷", "叔", "伯", "父", "哥", "郎", "生", "丁", "甲", "乙", "丙",
              "老者", "长老", "王", "将军", "护卫", "弟子")
FEMALE_HINTS = ("女", "娘", "姐", "妹", "姑", "婆", "妃", "后", "妻", "母")
DEFAULT_VOICE = "zh_male_yuanboxiaoshu_uranus_bigtts"
TTS_RATE = env("TTS_RATE", "+0%")     # 语速，可写 -10% / +15%
TTS_VOLUME = env("TTS_VOLUME", "+0%")

# ---------------- 画面 ----------------
COMFY_HOST = env("COMFY_HOST", "http://127.0.0.1:8188")
COMFY_WORKFLOW = env("COMFY_WORKFLOW", str(ROOT / "assets" / "workflow_api.json"))
IMAGE_DRAFT_W, IMAGE_DRAFT_H = 720, 1280     # 抽卡尺寸（原生 9:16）
IMAGE_FINAL_W, IMAGE_FINAL_H = 1080, 1920    # 直接到视频分辨率（9:16）

# ---------------- 角色 LoRA（可随时关）----------------
#
# 为什么加这个：
#     跨镜换脸是这个项目最大的短板 —— 实测分镜图之间人脸余弦只有 0.32。
#     2026-11-28 训了月白角色 LoRA（SD1.5 / Counterfeit），ComfyUI 出图验证
#     与角色参考图的相似度 0.72，基本追平「同角色参考图之间」的上限 0.71。
#
# 为什么默认关闭（空字符串）：
#     1. LoRA 只对 SD1.5 底模有效，SDXL 工作流里没有 LoraLoader 节点；
#     2. 不同角色要不同的 LoRA，写死等于绑死一个月白；
#     3. 别人拿到这套代码时，assets/loras 里可能根本没有对应的文件 ——
#        默认开着会直接报错。所以默认关，谁要用谁在设置页打开。
#
# 怎么开：
#     设置页 → 输出 → 本地出图 → 角色 LoRA 选 yuebai_v1；或者 .env 里
#     COMFY_LORA=yuebai_v1.safetensors
# 怎么关：
#     同一处选「关闭」，或把 COMFY_LORA 清空。改完立刻生效，不用重启。
COMFY_LORA = env("COMFY_LORA", "")
# 强度：实测 0.7~0.9 比较稳；>1.0 会把画风一起拉歪；0 = 无效（要关请清空名称）
COMFY_LORA_STRENGTH = float(env("COMFY_LORA_STRENGTH", "0.8") or 0.8)

# ---------------- 成片输出分辨率 ----------------
# 720p / 1080p / 4k。4k 走本地 Lanczos 超分（免费），
# 想真原生 4K 就把 VIDEO_PROVIDER 换成 kling 并在 resolution 里指定。
OUTPUT_RESOLUTION = env("OUTPUT_RESOLUTION", "1080p")
OUTPUT_SIZES = {
    "720p": (720, 1280),
    "1080p": (1080, 1920),
    "4k": (2160, 3840),
}
# 放大后锐化强度（ffmpeg unsharp 的 luma 强度，0 = 不锐化）
#
# 实测（832x1216 单遍 → Lanczos 放大到 1248x1824，拉普拉斯方差越大越锐）：
#     不锐化     387
#     0.5        631   ← 原来默认，太弱，看着还是软
#     1.0        918
#     1.5       1240   ← 采用：线条实，没有明显白边
#     2.0       1583   开始出现边缘光晕
#     2.5       1940   明显过锐，线稿出现白边
# 对照：ComfyUI hires fix 的清晰度只有 855（d0.45）/ 1129（d0.55），
# 所以「单遍出图 + 这个锐化」比 hires fix 更锐，而且不占显存。
# ⚠️ 必须显式 float()：env() 返回字符串，之前写成
# OUTPUT_UPSCALE_SHARPEN = env(...) 拿到的是 "1.5" 这个字符串，
# 平时没被用到所以没暴露；一旦拿去和数字比较、或拼进滤镜串就会出错。
OUTPUT_UPSCALE_SHARPEN = float(env("OUTPUT_UPSCALE_SHARPEN", "1.5"))

# 抽卡尺寸：draft=720×1280（快，约 13 秒/张）｜final=1080×1920（慢，约 23 秒/张）
# 成片最后会统一到 OUTPUT_RESOLUTION，所以抽卡用 draft 通常够用
IMAGE_GEN_SIZE = env("IMAGE_GEN_SIZE", "draft")
IMAGE_GEN_SIZES = {
    "draft": (720, 1280),
    "final": (1080, 1920),
}


def image_gen_size():
    """返回抽卡用的 (宽, 高)。"""
    if IMAGE_MODEL == "sdxl":
        return (SDXL_FINAL_W, SDXL_FINAL_H) if IMAGE_GEN_SIZE == "final" else (SDXL_DRAFT_W, SDXL_DRAFT_H)
    return IMAGE_GEN_SIZES.get(IMAGE_GEN_SIZE, (720, 1280))
IMAGE_MAX_RETRY = int(env("IMAGE_MAX_RETRY", "12"))
IMAGE_QUALITY_MIN_VAR = float(env("IMAGE_QUALITY_MIN_VAR", "600"))

# ---------------- 视频 ----------------
# 电影调色强度。0 = 完全不调色（成片阶段能省 100 秒左右），
# 0.5 = 轻、1.0 = 标准、1.5 = 强烈。可在「设置」页里改。
GRADE_STRENGTH = 1.0
VIDEO_W, VIDEO_H = 1080, 1920      # 抖音竖屏
VIDEO_FPS = int(env("VIDEO_FPS", "30"))
ZOOM_SPEED = float(env("ZOOM_SPEED", "0.0008"))   # Ken Burns 每秒缩放增量
USE_NVENC = env("USE_NVENC", "1") == "1"

# ---------------- 通知 ----------------
FEISHU_WEBHOOK = env("FEISHU_WEBHOOK", "")
FEISHU_SECRET = env("FEISHU_SECRET", "")
# 飞书机器人「自定义关键词」：消息必须包含才放行
FEISHU_KEYWORD = env("FEISHU_KEYWORD", "告警漫剧")

# ---------------- 调度 ----------------
# 凌晨 00:30 之后跑，走低价时段（配合操作系统的计划任务使用）
BATCH_HOUR = int(env("BATCH_HOUR", "0"))
BATCH_MINUTE = int(env("BATCH_MINUTE", "30"))

# ---------------- 插件供应商（改这里换技术栈）----------------
SCRIPT_PROVIDER = env("SCRIPT_PROVIDER", "deepseek")
IMAGE_PROVIDER = env("IMAGE_PROVIDER", "comfyui")
VIDEO_PROVIDER = env("VIDEO_PROVIDER", "null")
TTS_PROVIDER = env("TTS_PROVIDER", "edge")
BGM_PROVIDER = env("BGM_PROVIDER", "synth")
EDIT_PROVIDER = env("EDIT_PROVIDER", "rhythm")
LOG_PROVIDER = env("LOG_PROVIDER", "excel")

# ---- 扩展能力：3D 场景 ----
SCENE3D_PROVIDER = env("SCENE3D_PROVIDER", "placeholder")
SCENE3D_FALLBACK = env("SCENE3D_FALLBACK", "placeholder")
BLENDER_EXE = env("BLENDER_EXE", "")

# ---- 扩展能力：电台 ----
RADIO_PROVIDER = env("RADIO_PROVIDER", "simple")
RADIO_FALLBACK = env("RADIO_FALLBACK", "manual")

# ---- 外部工具 ----
FFMPEG_EXE = env("FFMPEG_EXE", "")
FFPROBE_EXE = env("FFPROBE_EXE", "")

MEMORY_PROVIDER = env("MEMORY_PROVIDER", "json_file")

# ---------- 各家大模型的 Key（用哪个填哪个）----------
DASHSCOPE_API_KEY = env("DASHSCOPE_API_KEY", "")
DASHSCOPE_BASE_URL = env("DASHSCOPE_BASE_URL", "")
MOONSHOT_API_KEY = env("MOONSHOT_API_KEY", "")
MOONSHOT_BASE_URL = env("MOONSHOT_BASE_URL", "")

# 狼人杀跨模型对局用的各家官方渠道（OpenAI 兼容）。不配不影响主链路。
# base 给默认值，用户只需在 .env 填对应 KEY。
DASHSCOPE_BASE_URL = env("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
MOONSHOT_BASE_URL = env("MOONSHOT_BASE_URL", "https://api.moonshot.cn/v1")
GLM_API_KEY = env("GLM_API_KEY", "")
GLM_BASE_URL = env("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
MINIMAX_API_KEY = env("MINIMAX_API_KEY", "")
MINIMAX_BASE_URL = env("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")
MIMO_API_KEY = env("MIMO_API_KEY", "")
MIMO_BASE_URL = env("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1")
ZHIPU_API_KEY = env("ZHIPU_API_KEY", "")
ZHIPU_BASE_URL = env("ZHIPU_BASE_URL", "")
ARK_API_KEY = env("ARK_API_KEY", "")
ARK_BASE_URL = env("ARK_BASE_URL", "")
SILICONFLOW_API_KEY = env("SILICONFLOW_API_KEY", "")
SILICONFLOW_BASE_URL = env("SILICONFLOW_BASE_URL", "")
OPENAI_API_KEY = env("OPENAI_API_KEY", "")
OPENAI_BASE_URL = env("OPENAI_BASE_URL", "")
OLLAMA_HOST = env("OLLAMA_HOST", "")
OLLAMA_BASE_URL = env("OLLAMA_BASE_URL", "")

# ---------- 图像 ----------
# 豆包 Seedream（火山方舟），复用 ARK_API_KEY / JIMENG_BASE_URL
# 实测画风准确度比本地 SD1.5 高 5 分，汉服结构能画对
DOUBAO_IMAGE_MODEL = env("DOUBAO_IMAGE_MODEL", "doubao-seedream-5-5-261028")
DOUBAO_IMAGE_SIZE = env("DOUBAO_IMAGE_SIZE", "1080x1920")   # 竖屏
DOUBAO_IMAGE_PRICE = env("DOUBAO_IMAGE_PRICE", "0.20")      # 元/张
DOUBAO_WATERMARK = env("DOUBAO_WATERMARK", "off")           # off=去掉"豆包AI生成"

# 全局画风后缀：所有出图自动拼接在 prompt 后面
# 空字符串 = 不加
# 例：中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，低饱和浅灰调
IMAGE_STYLE_SUFFIX = env("IMAGE_STYLE_SUFFIX", "")

# 画风后缀的英文版（可选）。
# 为什么需要：IMAGE_STYLE_SUFFIX 允许写中文，出图前会过一遍 zh_to_en 翻译；
# 但词表不可能覆盖所有画风词，翻不出来的词会被丢掉、等于画风失效。
# 想让 SDXL 精确控风格时，直接把英文写在这里（优先用这个，跳过翻译）。
# 例：chinese ink painting style, rice paper texture, ink brush strokes,
#     freehand brushwork, negative space, low saturation, light grey tone
IMAGE_STYLE_SUFFIX_EN = env("IMAGE_STYLE_SUFFIX_EN", "")

# 首跑时自动生成角色定妆照（用于跨镜一致性）
# 关掉的话需要手动放 chapter_dir/characters/<角色名>.png
AUTO_CHAR_REF = env("AUTO_CHAR_REF", "1").lower() not in ("0", "false", "off")

# 角色三视图：把正面/侧面/背面拼成一张当参考图。
# 实测一致度：单张 ~70%，宽松三视图 ~50%，严格三视图 ~85%。
# 前提是三张图必须同服装同姿势同背景、仅角度不同，否则模型会平均化反而更差。
# 关掉则退回单张定妆照。
CHAR_SHEET = env("CHAR_SHEET", "1").lower() not in ("0", "false", "off")

# 画面延续：出下一镜时把上一镜的成品图也作为参考图传进去。
# 定妆照锁「这个人长什么样」，上一镜锁「这一刻他在哪、什么姿态、什么光」。
# 关掉的话每镜独立生成，镜与镜之间会像幻灯片。
SHOT_CARRY_OVER = env("SHOT_CARRY_OVER", "1").lower() not in (
    "0", "false", "off")

# 场景锚点：出图时把「同场景第一张已生成的图」也带上。
# 只传上一镜的话，隔了几个镜头的同场景会慢慢漂移
# （墙变石墙、纸窗变木格窗）。锚点把环境拽回原貌。
SCENE_ANCHOR_REF = env("SCENE_ANCHOR_REF", "1").lower() not in (
    "0", "false", "off")

# 文本向量化（记忆层的语义检索/去重）
# 可选：local（本地 sentence-transformers，零成本，推荐）
#       / siliconflow / doubao / qwen / openai
#       / mock（随机向量，只能跑通流程）
EMBEDDING_PROVIDER = env("EMBEDDING_PROVIDER", "local")
EMBEDDING_FALLBACK = env("EMBEDDING_FALLBACK", "")

# 本地向量模型
LOCAL_EMBED_MODEL = env("LOCAL_EMBED_MODEL", "BAAI/bge-small-zh-v1.5")
ST_CACHE_DIR = env("ST_CACHE_DIR", "")   # 空 = 项目下 models/

# 硅基流动（bge-m3 免费额度）
SILICONFLOW_API_KEY = env("SILICONFLOW_API_KEY", "")
SILICONFLOW_BASE_URL = env("SILICONFLOW_BASE_URL",
                           "https://api.siliconflow.cn/v1")

# 视觉特征记忆：图片向量模型（硅基流动多模态，免费额度）
VL_EMBED_MODEL = env("VL_EMBED_MODEL", "Qwen/Qwen3-VL-Embedding-8B")

# 人脸身份模型包（InsightFace）
#   buffalo_s  约 100MB  精度 99.5%，快 3-4 倍（默认）
#   buffalo_l  约 281MB  精度 99.8%，小脸检出更好
# 两个可以同时下载到 models/models/ 下，运行时切换不影响已缓存的基准
FACE_MODEL = env("FACE_MODEL", "buffalo_s")

# 视觉一致性阈值：生成图和角色基准向量的余弦相似度
# 低于这个值说明「画出来的不是这个人」，触发重做
VL_SIM_WARN = float(env("VL_SIM_WARN", "0.75"))
VL_SIM_FAIL = float(env("VL_SIM_FAIL", "0.65"))

# 是否用视觉向量做角色一致性校验（关掉则只用原有像素指纹）
VL_CHECK_ENABLED = env("VL_CHECK_ENABLED", "1").lower() not in (
    "0", "false", "off")

# 视觉校验用哪套检测器
#   off   关闭
#   face  ArcFace 人脸身份（真人/写实短剧用）
#   clip  CLIP 语义向量（风格化内容，实测精度不足）
#   auto  按 FACE_CHECK_ENABLED 决定（默认）
#
# 为什么默认 off：

#   · 水墨/国漫：实测 CLIP 同一人 0.92 / 不同人 0.79（只差 0.13），
#     ArcFace 不同人也有 0.50、且风格化人脸经常检不出——
#     两套都判不了风格化内容，硬开会乱报。
#   · 真人短剧：ArcFace 才是主场，打开 FACE_CHECK_ENABLED=1 即可。
VISUAL_CHECK_MODE = env("VISUAL_CHECK_MODE", "auto")
FACE_CHECK_ENABLED = env("FACE_CHECK_ENABLED", "0").lower() not in (
    "0", "false", "off")

# ArcFace 阈值（余弦相似度，官方常用 0.45 WARN / 0.32 FAIL）
FACE_SIM_WARN = float(env("FACE_SIM_WARN", "0.45"))
FACE_SIM_FAIL = float(env("FACE_SIM_FAIL", "0.32"))

# 批内聚类离群检测：同一角色的所有镜头互相比较，找明显偏离的
# 不与定妆照比——实测 CLIP 同一人 0.92 / 不同人 0.79，差距只有 0.13，
# 拿基准比阈值定在哪都是错的；批内相对比较不受这个限制。
CLUSTER_AUDIT = env("CLUSTER_AUDIT", "1").lower() not in (
    "0", "false", "off")
# 判据用「中位数 - sigma × MAD」而不是标准差：
# 实测一组正常镜头 avg_sim 0.821 ± 0.028，标准差太小会误报，
# 而且真有离群时标准差会被离群点本身拉大，反而抓不到。
# 2.5 是找离群的常用保守取值。
CLUSTER_AUDIT_SIGMA = float(env("CLUSTER_AUDIT_SIGMA", "2.5"))
# 少于这个镜头数就不判（3 个以下没法判断谁是异类）
CLUSTER_AUDIT_MIN_GROUP = int(env("CLUSTER_AUDIT_MIN_GROUP", "3"))
# 绝对下限：平均相似度低于此值才算问题
# 防止「一整组图都很差时，相对判断挑出相对好的那个」
CLUSTER_AUDIT_FLOOR = float(env("CLUSTER_AUDIT_FLOOR", "0.75"))

# ---- 多 AI 博弈（狼人杀）----
# 温度调高一点：打牌需要一定的不可预测性，太确定会变成背套路
GAME_TEMPERATURE = float(env("GAME_TEMPERATURE", "0.9"))
# 单次发言/决策的 token 上限（发言只要 1-3 句，不需要长文本）
GAME_MAX_TOKENS = int(env("GAME_MAX_TOKENS", "500"))

# 记忆检索：开启后生成时按语义相关度挑摘要，而不是只取最近 N 条
MEMORY_SEMANTIC_RETRIEVE = env(
    "MEMORY_SEMANTIC_RETRIEVE", "1").lower() not in ("0", "false", "off")

# 语义去重阈值：余弦相似度超过这个值视为重复
MEMORY_DEDUP_SIM = float(env("MEMORY_DEDUP_SIM", "0.92"))

# 出完图后自动发现离群镜头并用定妆照重做
AUTO_FIX_OUTLIERS = env("AUTO_FIX_OUTLIERS", "0").lower() not in (
    "0", "false", "off")

# 视频生成后自动做一致性校验（检测人物崩坏/画面漂移）
AUTO_CHECK_VIDEO = env("AUTO_CHECK_VIDEO", "1").lower() not in (
    "0", "false", "off")

# 视频校验阈值
VIDEO_FIRST_SIM = env("VIDEO_FIRST_SIM", "0.82")   # 第一帧 vs 输入图
VIDEO_DRIFT_SIM = env("VIDEO_DRIFT_SIM", "0.55")   # 中间/结尾 vs 第一帧

# 视频提示词（2026-11-28 加）
#
# 改之前：编排层给视频模型传的是 shot["image_prompt_en"] 一句静态描述，
#         action_en / env_motion / camera / emotion_en 全被丢掉，
#         所以成片是「静帧 + 轻微晃动」。
# 现在：core/video_prompt.py 专门拼「只驱动运动」的提示词。
# VIDEO_PROMPT=motion（默认）用新逻辑；VIDEO_PROMPT=off 退回旧行为。
VIDEO_PROMPT = env("VIDEO_PROMPT", "motion")

# 单镜视频最长秒数。
# 为什么默认 8 而不是引擎上限：引擎 seedance-2-5 支持 30 秒、2-0 支持 15 秒，
# 但 ¥1.51/秒（720p）时 15 秒 = ¥22.65 一条，默认放太宽容易一集跑出意外金额。
# 要拍打斗长镜头就 .env 里调 VIDEO_MAX_SECONDS=15。
VIDEO_MAX_SECONDS = int(env("VIDEO_MAX_SECONDS", "8"))

# 预设画风（Web 设置页里可一键选）
IMAGE_STYLE_PRESETS = {
    "水墨": ("中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，"
             "低饱和浅灰调"),
    "日系": ("日系动画风格，赛璐璐上色，清新明快，柔和光源，"
             "细腻线条"),
    "写实": ("电影级写实摄影，浅景深，自然光，真实皮肤质感，"
             "35mm 胶片质感"),
    "国漫": ("中国动画风格，厚涂笔触，色彩饱满，光影层次丰富，"
             "电影感构图"),
    "古风": ("古风插画，工笔重彩，绢本设色，细腻纹理，典雅色调"),
}

SD_WEBUI_URL = env("SD_WEBUI_URL", "http://127.0.0.1:7860")
OPENAI_IMAGE_API_KEY = env("OPENAI_IMAGE_API_KEY", "")
OPENAI_IMAGE_BASE_URL = env("OPENAI_IMAGE_BASE_URL", "")
OPENAI_IMAGE_MODEL = env("OPENAI_IMAGE_MODEL", "")
OPENAI_IMAGE_PRICE = env("OPENAI_IMAGE_PRICE", "0.05")

# ---------- 图生视频 ----------
KLING_API_KEY = env("KLING_API_KEY", "")
KLING_BASE_URL = env("KLING_BASE_URL", "https://api-singapore.klingai.com")
KLING_MODEL = env("KLING_MODEL", "kling-2.6")
KLING_DURATION = int(env("KLING_DURATION", "5"))        # 只能 5 或 10
KLING_RESOLUTION = env("KLING_RESOLUTION", "1080p")     # 720p / 1080p
KLING_AUDIO = env("KLING_AUDIO", "off")                 # off / native
KLING_IMAGE_FORMAT = env("KLING_IMAGE_FORMAT", "data_uri")  # data_uri / base64

# 兼容旧配置名（早期按 JWT 写的，已经不用了）
KLING_ACCESS_KEY = env("KLING_ACCESS_KEY", "")
KLING_SECRET_KEY = env("KLING_SECRET_KEY", "")
JIMENG_API_KEY = env("JIMENG_API_KEY", "")
JIMENG_BASE_URL = env("JIMENG_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
JIMENG_MODEL = env("JIMENG_MODEL", "doubao-seedance-2-0-mini-260615")
JIMENG_RESOLUTION = env("JIMENG_RESOLUTION", "720p")
JIMENG_DURATION = int(env("JIMENG_DURATION", "4"))     # 最短 4 秒，比可灵省
JIMENG_AUDIO = env("JIMENG_AUDIO", "off")             # off / native
JIMENG_PRICE_PER_SEC = env("JIMENG_PRICE_PER_SEC", "0.60")
VIDU_API_KEY = env("VIDU_API_KEY", "")
HAILUO_API_KEY = env("HAILUO_API_KEY", "")
HAILUO_GROUP_ID = env("HAILUO_GROUP_ID", "")

# ---------- 语音 ----------
VOLC_TTS_APPID = env("VOLC_TTS_APPID", "")
VOLC_TTS_TOKEN = env("VOLC_TTS_TOKEN", "")

# ---------- 扩展位：真人 / 3D / 对口型（接口已留，未实现）----------
# 填了才算「可用」，不填时下拉里会显示但会提示未配置
REALISTIC_MODEL = env("REALISTIC_MODEL", "")        # 写实底模文件名
SDXL_MODEL = env("SDXL_MODEL", "animagine-xl-4.0.safetensors")   # SDXL 底模文件名

# ---------- 画面模型开关 ----------
# sd15 : Counterfeit-V2.5，约 11 秒/张，风格细腻但构图服从弱
# sdxl : Animagine XL 4.0，约 28 秒/张，特写/空镜/双人强得多
#        ⚠ 必须以 --lowvram 启动 ComfyUI，否则加载模型时进程直接崩
IMAGE_MODEL = env("IMAGE_MODEL", "sd15")             # sd15 | sdxl
SDXL_DRAFT_W, SDXL_DRAFT_H = 768, 1344               # 9:16 附近，64 的倍数
SDXL_FINAL_W, SDXL_FINAL_H = 832, 1472
SDXL_STEPS = int(env("SDXL_STEPS", "26"))
SDXL_CFG = float(env("SDXL_CFG", "6.0"))
# 整集一致性：同一 base seed + 固定步长偏移
# 实测同一集用固定 seed 家族，人物脸和画风都更稳
SDXL_BASE_SEED = int(env("SDXL_BASE_SEED", "20261030"))
SDXL_SEED_STRIDE = int(env("SDXL_SEED_STRIDE", "7919"))

# 混合出图：这些镜头类型用 SDXL，其余用 SD1.5
# 只放"无人物"类型 —— 纯景物镜不会暴露画风差异，也不会换脸
# SDXL IP-Adapter（角色一致性）
# 实测 weight=0.75 时跨镜发型/服装/脸型最稳
SDXL_IPADAPTER = env("SDXL_IPADAPTER", "ip-adapter-plus_sdxl_vit-h.safetensors")
SDXL_CLIP_VISION = env("SDXL_CLIP_VISION",
                       "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors")
# ── IP-Adapter 权重（2026-11-27 实测标定，SDXL + animagine-xl-4.0）──
#
# 权重扫描（同 seed 同提示词，只改 weight，8 张对比）：
#     0.55  构图正常，单人，服装/发色能带过来          ← 采用
#     0.60  同上，脸更贴参考                            ← 对特写可提到这个值
#     0.70  画面崩：出现双脸/巨大涂抹块
#     0.85+ 完全崩，只剩衣料糊块
# 结论：0.55~0.60 是安全区，>=0.70 会把「定妆照的构图」也搬进画面。
SDXL_IPADAPTER_WEIGHT = float(env("SDXL_IPADAPTER_WEIGHT", "0.55"))   # 单人镜
SDXL_IPADAPTER_WEIGHT_PAIR = float(env("SDXL_IPADAPTER_WEIGHT_PAIR", "0.50"))
# 生效区间：end_at 提前结束，让提示词的场景/构图有机会接管
#   实测 1.0 时参考图构图（人物居中、背景空白）会污染整张图
SDXL_IPADAPTER_END_AT = float(env("SDXL_IPADAPTER_END_AT", "0.65"))

# ---------- 高清修复（hires fix）----------
# SDXL 直接出 1080p 会「拉大分辨率但细节不变」——1MP 以上的像素是凭空补的。
# 开启高清修复后走两遍：
#     第一遍 按 SDXL_DRAFT/FINAL 尺寸正常出图
#     第二遍 latent 放大 N 倍 → 低 denoise 重采样，把放大出来的模糊补成真细节
# 实测（RTX 3060 6GB）：832x1216 → 1248x1824，30 秒变 81 秒，细节明显更实。
# 关掉就是原来的单遍出图（快）。
SDXL_HIRES = env("SDXL_HIRES", "0") in ("1", "true", "yes", "on")
SDXL_HIRES_SCALE = float(env("SDXL_HIRES_SCALE", "1.5"))      # latent 放大倍数
SDXL_HIRES_DENOISE = float(env("SDXL_HIRES_DENOISE", "0.45"))  # 重采样强度，0.4~0.5 最稳
SDXL_HIRES_STEPS = int(env("SDXL_HIRES_STEPS", "20"))          # 第二遍步数（denoise 低，步数可以少）
# 第二遍的 cfg 略低于第一遍：cfg 太高会在放大阶段把纹理「雕刻」出来，显得脏
SDXL_HIRES_CFG = float(env("SDXL_HIRES_CFG", "6.0"))

# 角色定妆照目录（IP-Adapter 参考图）
# 文件名约定：<角色名>_<序号>.png 自动匹配；双人镜用 双人_月白林越.png
CHARS_DIR = env("CHARS_DIR",
                str(ROOT / "projects" / "断剑月白" / "chapter_001" / "chars"))
PAIR_REF_NAME = env("PAIR_REF_NAME", "双人_月白林越.png")

SDXL_SHOT_TYPES = set(
    t.strip() for t in env("SDXL_SHOT_TYPES", "空镜").split(",") if t.strip()
)
BLENDER_EXE = env("BLENDER_EXE", "")                # blender 可执行文件
BLENDER_BLEND_FILE = env("BLENDER_BLEND_FILE", "")  # 3D 场景文件
BLENDER_SAMPLES = int(env("BLENDER_SAMPLES", "64"))

LIPSYNC_PROVIDER = env("LIPSYNC_PROVIDER", "")      # local（Wav2Lip）/ http（云端或自建代理）
LIPSYNC_API_KEY = env("LIPSYNC_API_KEY", "")
LIPSYNC_PRICE_MIN = env("LIPSYNC_PRICE_MIN", "1.0")
# http 形态：multipart 上传视频+音频 → 轮询 → 下载（适配 HeyGen/闪剪/智影/EMO 或自建代理）
LIPSYNC_ENDPOINT = env("LIPSYNC_ENDPOINT", "")
# 可灵形态：它只接受公网 URL（没有文件上传接口），
# 所以把视频临时拷到「被 nginx 暴露的目录」，任务结束即删
LIPSYNC_PUBLIC_DIR = env("LIPSYNC_PUBLIC_DIR", "")
LIPSYNC_PUBLIC_URL = env("LIPSYNC_PUBLIC_URL", "")
# 安全开关：把素材挂到公网目录有暴露风险（目录可被扫描/枚举），默认关闭。
# 推荐姿势是 OSS 私有桶 + 短时效签名 URL；这里只作为应急开关。
LIPSYNC_ALLOW_PUBLIC_UPLOAD = env("LIPSYNC_ALLOW_PUBLIC_UPLOAD", "0")
# 素材托管模式：oss（私有桶签名 URL，推荐）/ public_dir（应急）/ 空=自动判断
LIPSYNC_UPLOAD_MODE = env("LIPSYNC_UPLOAD_MODE", "")
# 阿里云 OSS 私有桶（只授权该 bucket 读写即可；对象默认不可公开访问）
LIPSYNC_OSS_ENDPOINT = env("LIPSYNC_OSS_ENDPOINT", "")
LIPSYNC_OSS_BUCKET = env("LIPSYNC_OSS_BUCKET", "")
LIPSYNC_OSS_ACCESS_KEY_ID = env("LIPSYNC_OSS_ACCESS_KEY_ID", "")
LIPSYNC_OSS_ACCESS_KEY_SECRET = env("LIPSYNC_OSS_ACCESS_KEY_SECRET", "")
LIPSYNC_OSS_PREFIX = env("LIPSYNC_OSS_PREFIX", "manju-lipsync/")
LIPSYNC_OSS_EXPIRES = env("LIPSYNC_OSS_EXPIRES", "900")   # 签名有效期（秒）
LIPSYNC_POLL_INTERVAL = env("LIPSYNC_POLL_INTERVAL", "5")   # 秒
LIPSYNC_TIMEOUT = env("LIPSYNC_TIMEOUT", "900")             # 秒，超时放弃
# local 形态：本地 Wav2Lip（6GB 显存建议 batch 4 / 分辨率 480）
WAV2LIP_DIR = env("WAV2LIP_DIR", "")
WAV2LIP_PYTHON = env("WAV2LIP_PYTHON", "")
WAV2LIP_CHECKPOINT = env("WAV2LIP_CHECKPOINT", "")
WAV2LIP_EXTRA_ARGS = env("WAV2LIP_EXTRA_ARGS", "")

VOICE_CLONE_PROVIDER = env("VOICE_CLONE_PROVIDER", "")
VOICE_CLONE_ID = env("VOICE_CLONE_ID", "")

# 降级链（逗号分隔）
SCRIPT_FALLBACK = env("SCRIPT_FALLBACK", "")
IMAGE_FALLBACK = env("IMAGE_FALLBACK", "placeholder")
VIDEO_FALLBACK = env("VIDEO_FALLBACK", "null")
TTS_FALLBACK = env("TTS_FALLBACK", "mock")
BGM_FALLBACK = env("BGM_FALLBACK", "none")
EDIT_FALLBACK = env("EDIT_FALLBACK", "")
LOG_FALLBACK = env("LOG_FALLBACK", "console")

# ---------------- 任务锁 ----------------
LOCK_TIMEOUT_MIN = int(env("LOCK_TIMEOUT_MIN", "3"))
LOCK_WAIT_MAX_MIN = int(env("LOCK_WAIT_MAX_MIN", "10"))
ALLOW_PARALLEL_SAME_PROJECT = env("ALLOW_PARALLEL_SAME_PROJECT", "0") == "1"

# ---------------- 重试与降级 ----------------
HEAD_CHECK_RETRY = int(env("HEAD_CHECK_RETRY", "3"))
VIDEO_MAX_RETRY = int(env("VIDEO_MAX_RETRY", "3"))
AUTO_FALLBACK = env("AUTO_FALLBACK", "1") == "1"
STRICT_MODE = env("STRICT_MODE", "0") == "1"

# ---------------- 预算（分项，单位元）----------------
SCRIPT_BUDGET = float(env("SCRIPT_BUDGET", "5"))
IMAGE_BUDGET = float(env("IMAGE_BUDGET", "10"))
TTS_BUDGET = float(env("TTS_BUDGET", "20"))
VIDEO_BUDGET_MAX = float(env("VIDEO_BUDGET_MAX", "100"))
COST_ALERT = float(env("COST_ALERT", "80"))

# ---------------- 磁盘与归档 ----------------
DISK_WARN_PERCENT = int(env("DISK_WARN_PERCENT", "85"))
PROJECT_DISK_MAX_MB = int(env("PROJECT_DISK_MAX_MB", "2048"))
AUTO_CLEAN_HISTORY = env("AUTO_CLEAN_HISTORY", "0") == "1"
HISTORY_KEEP_DAYS = int(env("HISTORY_KEEP_DAYS", "30"))
HISTORY_MAX_FILES = int(env("HISTORY_MAX_FILES", "100"))

# ---------------- HTTP 限流 ----------------
# 单位：次/分钟，按 IP 独立计数。
#
# 默认 600/min（10 QPS）对单人够用，但：
#   · 新版前端一个页面就要发 8~10 个请求
#   · 任务页/监控页有轮询（3 秒一次）
#   · 多人同时用、或者一个人开好几个标签页
# 叠起来很容易摸到 10 QPS，然后整个界面开始 429。
# 所以放宽到 1200/min（20 QPS）—— 仍然能挡住脚本刷接口，但不误伤正常操作。
HTTP_RATE_API = int(env("HTTP_RATE_API", "1200"))
# 健康检查给高一点，监控程序可能高频轮询
HTTP_RATE_HEALTH = int(env("HTTP_RATE_HEALTH", "1200"))
# 登录保持严格，防爆破
HTTP_RATE_LOGIN = int(env("HTTP_RATE_LOGIN", "10"))

# ---------------- 鉴权开关 ----------------
# 三态：
#   ""  （不填）→ 用 projects/_users.json 里存的值（Web 端开关按钮写的那份）
#   "0"        → 强制关闭（本地单机/自动化测试，免登录）
#   "1"        → 强制开启（多人共用时必开）
#
# 为什么要有 .env 这一层：
#   原来只有 _users.json 一个来源，.env 里改了不生效，换台机器部署时
#   还得手工改 JSON；而且鉴权关闭时写 _users.json 要停服务才不会被覆盖。
#   加上这一层后，部署时只改 .env 就够了。
#
# 注意：填了 0 或 1 就是「强制」，会覆盖 UI 上的开关（启动时以 .env 为准）。
# 想让 UI 开关生效就别填这一项。
_auth_enabled_raw = env("AUTH_ENABLED", "").strip()
AUTH_ENABLED = (None if _auth_enabled_raw == ""
                else _auth_enabled_raw.lower() not in ("0", "false", "no", "off"))

# 登录 token 有效期（小时）。默认 7 天。
AUTH_TOKEN_TTL_HOURS = int(env("AUTH_TOKEN_TTL_HOURS", "168"))

# ---------------- 熔断（防止事故扩大）----------------
# 连续失败多少次就中止当前阶段。默认 5。
# 单个镜头偶发失败是正常的（模型抖动），但连着失败通常意味着
# 账号欠费 / 密钥失效 / 服务挂了 —— 这时候继续跑就是白烧钱。
# 设 0 表示关闭这个保护。
CIRCUIT_MAX_FAILS = int(env("CIRCUIT_MAX_FAILS", "5"))

# 单个阶段（出图/视频/配音）的花费上限，单位元。默认 0 = 不限。
# 防止参数配错导致「本想出 1 张图，结果跑了几百块」。
CIRCUIT_MAX_COST_YUAN = float(env("CIRCUIT_MAX_COST_YUAN", "0"))

# 当天累计花费上限，单位元。默认 0 = 不限。
# 超了就拒绝提交新任务（已有的跑完不拦）。
DAILY_COST_LIMIT_YUAN = float(env("DAILY_COST_LIMIT_YUAN", "0"))

# ---------------- 多机成本汇总 ----------------
# 每台机器各记各的账，但画钱时要能合起来看。
#
#   SPEND_REPORT_URL  中心机器的地址，例如 http://192.168.0.102:8501
#                     留空 = 单机模式，不上报
#   SPEND_NODE_NAME   这台机器在账本里的名字，默认取主机名
#   SPEND_REPORT_KEY  上报密钥，和中心机器的配置保持一致
#                     中心如果没配 key，这里也不用配
#
# 上报走后台线程，网络不通也不影响跑任务。
SPEND_REPORT_URL = env("SPEND_REPORT_URL", "")
SPEND_NODE_NAME = env("SPEND_NODE_NAME", "")
SPEND_REPORT_KEY = env("SPEND_REPORT_KEY", "")

# ---------------- MySQL 镜像（多机汇总中心用）----------------
# 默认关闭：单机用 SQLite 就够。
# 打开后本地照常写 SQLite，同时把每一笔账镜像到 MySQL，
# 方便多台机器汇总后用 SQL 做分析（BI / 报表 / 跨机器对账）。
#
#   USAGE_MYSQL       1 = 开启镜像
#   USAGE_MYSQL_HOST  中心机器地址（本机就是 127.0.0.1）
#   USAGE_MYSQL_PORT  默认 3306
#   USAGE_MYSQL_USER  建议用只给 SELECT/INSERT/UPDATE 的账号，别用 root
#   USAGE_MYSQL_PASSWORD
#   USAGE_MYSQL_DB    默认 manju
#
# 镜像失败只打日志，不影响记账（和上报线程同样的容错策略）。
USAGE_MYSQL = env("USAGE_MYSQL", "0") == "1"
USAGE_MYSQL_HOST = env("USAGE_MYSQL_HOST", "127.0.0.1")
USAGE_MYSQL_PORT = int(env("USAGE_MYSQL_PORT", "3306"))
USAGE_MYSQL_USER = env("USAGE_MYSQL_USER", "manju")
USAGE_MYSQL_PASSWORD = env("USAGE_MYSQL_PASSWORD", "")
USAGE_MYSQL_DB = env("USAGE_MYSQL_DB", "manju")

# ---------------- 记忆 ----------------
MEMORY_MAX_CHARS = int(env("MEMORY_MAX_CHARS", "1200"))
MEMORY_CORRUPT_POLICY = env("MEMORY_CORRUPT_POLICY", "degrade")

# ---------------- 剧情连贯 ----------------
# 状态继承（伤痕/服装跨镜保持）+ 生成后一致性检查
# 设 0 可关闭
STORY_HOOKS_ENABLED = env("STORY_HOOKS", "1") == "1"

# ---------------- 插件调用监控 ----------------
# off=关闭  entry=只打入口  exit=只打出口(默认)  all=入口+出口  verbose=含返回值
PLUGIN_TRACE = env("PLUGIN_TRACE", "exit")

# ---------------- 任务队列 ----------------
# 同时跑几个任务（单卡 GPU 建议 1；纯云端可以 2~3）
JOB_MAX_CONCURRENT = int(env("JOB_MAX_CONCURRENT", "1"))

# ---------------- 限速 ----------------
# 格式："key=值,key2=值2"，key 可以是 "image/doubao" 或 "image/*"
# QPS：每秒最多几次调用
RATE_QPS = env("RATE_QPS", "")
# 并发：同时最多几个在飞
RATE_CONCURRENCY = env("RATE_CONCURRENCY", "")
# 日配额：每天最多几次
RATE_DAILY = env("RATE_DAILY", "")
# 全局默认（0 = 不限）
RATE_DEFAULT_QPS = float(env("RATE_DEFAULT_QPS", "0"))
RATE_DEFAULT_CONCURRENCY = int(env("RATE_DEFAULT_CONCURRENCY", "0"))
RATE_DEFAULT_DAILY = int(env("RATE_DEFAULT_DAILY", "0"))

# ---------------- 成本告警阈值 ----------------
# 0 = 不限。超阈值会在 Web 和日志里提示，但不会中断任务
ALERT_PER_SHOT = float(env("ALERT_PER_SHOT", "2.0"))     # 单镜成本上限（元）
ALERT_PER_JOB = float(env("ALERT_PER_JOB", "200"))       # 单任务上限（元）
ALERT_DAILY = float(env("ALERT_DAILY", "300"))           # 日累计上限（元）
ALERT_VRAM_MB = float(env("ALERT_VRAM_MB", "5800"))      # 显存上限（MB，6GB 卡留 344MB 余量）

# ---------------- 告警通知 ----------------
# 低于此级别不推送（info / warn / error / critical）
ALERT_MIN_LEVEL = env("ALERT_MIN_LEVEL", "warn")
# 同一告警的去重冷却（秒）
ALERT_COOLDOWN_SEC = int(env("ALERT_COOLDOWN_SEC", "300"))
# 自定义 Webhook（留空则不启用）
ALERT_WEBHOOK_URL = env("ALERT_WEBHOOK_URL", "")
# 飞书机器人复用 FEISHU_WEBHOOK / FEISHU_SECRET

# ---------------- 缓存与资源管理 ----------------
# 配额（MB，0 = 不限）
RES_QUOTA_PROJECT_MB = int(env("RES_QUOTA_PROJECT_MB", "2048"))
RES_QUOTA_TOTAL_MB = int(env("RES_QUOTA_TOTAL_MB", "8192"))
# 清理策略
RES_LOG_KEEP_DAYS = int(env("RES_LOG_KEEP_DAYS", "14"))
RES_FRAMES_KEEP_DAYS = int(env("RES_FRAMES_KEEP_DAYS", "7"))
RES_SCRIPT_VERSIONS_KEEP = int(env("RES_SCRIPT_VERSIONS_KEEP", "10"))
RES_SHOT_VARIANTS_KEEP = int(env("RES_SHOT_VARIANTS_KEEP", "5"))
RES_SNAPSHOTS_KEEP = int(env("RES_SNAPSHOTS_KEEP", "10"))
# ComfyUI 模型目录（用于统计占用）
COMFY_MODELS_DIR = env("COMFY_MODELS_DIR", r"D:\ComfyUI\ComfyUI\models")

# ---------------- 回收站 ----------------
# 删除操作先进回收站，保留 N 天后自动清理
TRASH_KEEP_DAYS = int(env("TRASH_KEEP_DAYS", "7"))
# 是否启用回收站（0 = 删除即永久删除）
TRASH_ENABLED = env("TRASH_ENABLED", "1") == "1"

# ---------------- 导出 ----------------
EDIT_EXPORT_PACK = env("EDIT_EXPORT_PACK", "1") == "1"

# ---------------- 字幕字体 ----------------
# 留空 = 自动探测系统字体（Windows 用微软雅黑，macOS/Linux 依次试苹方/思源等）
# 想用特定字体（比如开源的思源黑体）就填绝对路径，例如：
#   SUBTITLE_FONT=D:/fonts/SourceHanSansSC-Bold.otf
# 为什么做成配置：原来硬编码 C:\Windows\Fonts\msyhbd.ttc，
# 换 Linux 出片就得改代码；而且微软雅黑是 Windows 授权字体，
# 商业交付时换开源字体（SIL OFL）更干净。
SUBTITLE_FONT = env("SUBTITLE_FONT", "")


def ensure_dirs():
    """确保数据目录存在（启动时调一次）。

为什么集中在这里建：之前每个模块自己 mkdir，
有的写 parents=True 有的没写，换个启动顺序就 FileNotFoundError。"""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
