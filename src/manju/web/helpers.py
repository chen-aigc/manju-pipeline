# -*- coding: utf-8 -*-
"""路由共用的小工具（无状态）。

为什么单独一层：
    jobs 路由要用「找成片」「读 JSON」，但这些在 server.py 里
    被 20+ 处引用，属于公共设施，不该挂在某个 router 下。
    放这里之后 server.py 和 routers 引用同一份实现，行为不变。

放什么：
    · 纯函数：给输入算输出，不读写全局状态
不放什么：
    · 需要 manager / 路径单例的东西（那些在 state.py / paths.py）
"""
import json
from pathlib import Path

from .. import config
from .paths import proj_dir as _proj_dir


# 成片可能被导出成各种名字。按优先级从「标准名」到「语义化名」依次找。
#
# 为什么需要这个：
#   剪辑交付时会改名（断剑月白_第一章_雪夜.mp4），而这里一直只认
#   chapter_001.mp4，于是界面上明明有 118 MB 的成片却显示「未成片」。
#   与其要求用户改名，不如让读取端认几种常见写法。
#
# 顺序为什么这么排：
#   完整版（带配音）要排在无声版前面。实测同一集同时存在
#   「_无声版.mp4」和「_第一章_雪夜.mp4」，前者 122 MB 后者 119 MB，
#   按大小挑会挑到无声版——用户点开发现没声音。
_CHAPTER_VIDEO_CANDIDATES = (
    "chapter_{num:03d}.mp4",          # 标准名（剪辑脚本产出，最可信）
    "{name}_第一章_雪夜.mp4",          # 语义化命名（完整版）
    "{name}_完整版.mp4",
    "{name}_无声版.mp4",
    "_video_only.mp4",
    "_video_noaudio.mp4",
)

def read_json(path, default=None):
    """读 JSON，失败返回 default（不抛异常）。

为什么吞异常：这些文件是上一阶段工序写的中间产物，
读的时候可能正被写、可能被手工改坏；一个坏文件不该让整个页面 500，
返回默认值让界面显示「暂无数据」更合理。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default

def chapter_video(d, name, num):
    """在一集的目录里找成片，返回 Path 或 None。"""
    d = Path(d)
    for pat in _CHAPTER_VIDEO_CANDIDATES:
        try:
            p = d / pat.format(num=int(num), name=str(name))
        except Exception:  # noqa: BLE001
            continue
        if p.is_file() and p.stat().st_size > 1024:
            return p

    # 兜底：根目录下最大的那个 mp4（排除 _video_* 中间产物之外都算）
    try:
        cands = [p for p in d.glob("*.mp4")
                 if p.is_file() and p.stat().st_size > 1024]
        if cands:
            cands.sort(key=lambda p: p.stat().st_size, reverse=True)
            return cands[0]
    except Exception:  # noqa: BLE001
        pass
    return None

# 兼容旧名字
_read_json = read_json
_chapter_video = chapter_video

def fmt_ts(ts):
    """把时间戳格式化成「2026-12-06 02:41」。

为什么不用 datetime.fromtimestamp(...).strftime：
这里只要本机时区，少一次对象创建；而且在 Windows 上
localtime 对 0 值返回空串更可控（界面上显示空白比显示 1970 好）。"""
    if not ts:
        return ""
    import time as _t
    return _t.strftime("%Y-%m-%d %H:%M", _t.localtime(ts))

def name_quote(name):
    """把项目名编码成能放进 URL 的形式（中文名必需）。

为什么单独包一层：封面图地址是拼出来的 <img src="/media/...">，
中文项目名不编码会被浏览器截断，缩略图 404。"""
    from urllib.parse import quote
    return quote(name)

# 兼容旧名字
_fmt_ts = fmt_ts

def guess_kind(ext: str) -> str:
    """按扩展名猜素材类型（image / video / audio / other）。

为什么按扩展名而不是嗅探文件头：
这里只是给人工归位时排序用的粗分类，猜错代价很小；
嗅探要读文件头，几十个素材会明显拖慢待认领列表。"""
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        return "image"
    if ext in (".mp4", ".mov", ".webm", ".mkv"):
        return "video"
    return "audio"

# 兼容旧名字
_guess_kind = guess_kind

def key_status():
    """返回 [{name, label, set, required}]。绝不包含值。"""
    out = []
    for name, label, required in KEY_STATUS:
        raw = getattr(config, name, "") or ""
        out.append({
            "name": name,
            "label": label,
            "set": bool(str(raw).strip()),
            "required": required,
        })
    return out

# 兼容旧名字
_key_status = key_status

def build_preview(op, params):
    """为不同操作生成预览。"""
    try:
        if op in ("resource.cleanup", "resource.lru"):
            from ..core.resources import resources
            if op == "resource.cleanup":
                r = resources.cleanup(
                    dry_run=True,
                    max_safety=params.get("max_safety") or "safe",
                    kinds=params.get("kinds"))
            else:
                r = resources.lru_evict(
                    target_free_mb=int(params.get("target_free_mb") or 500),
                    dry_run=True)
            return {
                "freed_mb": r.get("freed_mb", 0),
                "affected_count": r.get("removed_count", 0),
                "summary": f'将删除 {r.get("removed_count", 0)} 个文件/目录（先进回收站）',
                "sample": [x.get("path") for x in (r.get("removed") or [])[:5]],
            }

        if op == "batch.delete":
            from ..core.assets_mgr import BatchOps
            name = params.get("project") or ""
            ch = int(params.get("chapter") or 1)
            shots = params.get("shots") or []
            d = _proj_dir(name) / (f"chapter_{ch:03d}") if name else None
            if d and d.exists():
                bo = BatchOps(d)
                pv = bo.preview("delete", shots, extra={})
                return {
                    "freed_mb": pv.get("total_size_mb", 0),
                    "affected_count": pv.get("count", 0),
                    "summary": f'将把 {pv.get("count", 0)} 个镜头的产物移入回收站',
                    "sample": [f'镜头 {x["index"]}' for x in (pv.get("items") or [])[:10]],
                }
            return {"summary": "项目或集不存在"}

        if op in ("trash.purge", "trash.clear"):
            from ..core.trash import trash
            tid = params.get("trash_id") or ""
            if tid:
                it = trash.get(tid)
                if it:
                    return {
                        "freed_mb": it.get("total_mb", 0),
                        "affected_count": len(it.get("items") or []),
                        "summary": f'将永久删除 {len(it.get("items") or [])} 个文件（{it.get("total_mb", 0):.1f} MB），无法还原',
                        "sample": [x.get("name") for x in (it.get("items") or [])[:8]],
                    }
            st = trash.stats()
            return {
                "freed_mb": st.get("total_mb", 0),
                "affected_count": st.get("count", 0),
                "summary": f'将清空整个回收站（{st.get("count", 0)} 个条目，{st.get("total_mb", 0):.1f} MB），无法还原',
            }

        if op == "project.delete":
            from ..core.resources import size_of
            name = params.get("name") or ""
            p = _proj_dir(name) if name else None
            if p and p.exists():
                mb = size_of(p) / 1024 / 1024
                return {"freed_mb": round(mb, 1),
                        "summary": f"将删除项目 {name}（{mb:.1f} MB）"}
            return {"summary": f"项目 {name} 不存在"}

        if op == "chapter.delete":
            name = params.get("name") or ""
            ch = int(params.get("chapter") or 1)
            p = _proj_dir(name) / (f"chapter_{ch:03d}") if name else None
            if p and p.exists():
                from ..core.resources import size_of
                mb = size_of(p) / 1024 / 1024
                return {"freed_mb": round(mb, 1),
                        "summary": f"将删除 {name} 第 {ch} 集（{mb:.1f} MB）"}
            return {"summary": "目录不存在"}

        if op == "snapshot.delete":
            return {"summary": f'将删除快照 {params.get("dir") or ""}'}

        if op == "snapshot.restore":
            return {"summary": f'将用快照 {params.get("dir") or ""} 覆盖当前文件'}

        if op == "script.rollback":
            return {"summary": f'将把剧本回滚到版本 {params.get("version") or ""}'}

        if op == "user.delete":
            return {"summary": f'将删除用户 {params.get("name") or ""}'}

        if op == "alerts.clear":
            from ..core.alerting import alerts
            n = alerts.stats().get("total", 0)
            return {"affected_count": n, "summary": f"将清空 {n} 条告警"}

        if op == "auth.disable":
            return {"summary": "关闭后任何人都能访问本系统"}

    except Exception as exc:  # noqa: BLE001
        return {"summary": f"预览失败：{exc!r}"}
    return {}

# 兼容旧名字
_build_preview = build_preview

# ---------------------------------------------------------------- 常量
# ---------------------------------------------------------------- 记忆

# ---------------------------------------------------------------- 设置

# ---------------------------------------------------------------- 常量
from pathlib import Path as _Path  # noqa: F401  常量里可能用到 Path

MEM_SECTIONS = ("characters", "props", "world", "visual", "production", "plot")

EDITABLE = (
    "SCRIPT_PROVIDER", "IMAGE_PROVIDER", "VIDEO_PROVIDER", "TTS_PROVIDER",
    "BGM_PROVIDER", "EDIT_PROVIDER", "LOG_PROVIDER",
    # 3D 场景实现：blender（要装 Blender）或 placeholder（纯色占位，用来跑通流程）
    "SCENE3D_PROVIDER",
    "OUTPUT_RESOLUTION", "OUTPUT_UPSCALE_SHARPEN", "IMAGE_GEN_SIZE",
    "VIDEO_BUDGET_MAX", "COST_ALERT", "SCRIPT_BUDGET", "IMAGE_BUDGET",
    "TTS_BUDGET", "MEMORY_MAX_CHARS", "STRICT_MODE", "AUTO_FALLBACK",
    "EDIT_EXPORT_PACK", "PROJECT_DISK_MAX_MB",
    # 画风
    "IMAGE_STYLE_SUFFIX",
    # 电影调色强度：0 = 不调色（成片阶段能省 100 秒）
    "GRADE_STRENGTH",
    # 云端模型
    "DOUBAO_IMAGE_MODEL", "DOUBAO_IMAGE_SIZE",
    "JIMENG_MODEL", "JIMENG_RESOLUTION", "JIMENG_DURATION",
    # 本地出图模型切换（只在 IMAGE_PROVIDER=comfyui 时有意义）
    #   sd15 → Counterfeit-V2.5 + hanfuSong LoRA，约 15 秒/张，风格细腻但构图弱
    #   sdxl → Animagine XL 4.0，约 30 秒/张，特写/空镜/双人强得多
    #   SDXL_HIRES → SDXL 出图后再 latent 放大 + 低 denoise 重采样，
    #                多花约 50 秒换更实的细节（1080p 成片才看得出来）
    "IMAGE_MODEL", "SDXL_HIRES",
    # 角色 LoRA 开关（2026-11-28 加）
    #   空字符串 = 关闭（工作流里的 LoraLoader 节点会被旁路掉，等价于没挂）
    #   填文件名 = 开启，如 yuebai_v1.safetensors
    # 放进 EDITABLE 的目的是「随时可以关」：设置页改完立刻生效，不用改 .env、不用重启。
    # 默认关是刻意的 —— LoRA 只对 SD1.5 有效，且别人拿到的包里可能没有这个文件。
    "COMFY_LORA", "COMFY_LORA_STRENGTH",
    # 配音
    "VOLC_TTS_VOICE", "TTS_VOICE_WANBAI", "TTS_VOICE_LINYUE",
)

# 前端只读展示「某个密钥有没有填」，永远不返回值本身。

#
# 为什么只给布尔：
#   密钥类配置故意不能在线编辑（安全设计）。但用户需要一个地方确认
#   「我到底填了没有、要不要去改 .env」。给个「已配置 / 未配置」就够，
#   连长度都不给 —— 长度能缩小爆破范围。
KEY_STATUS = (
    ("LLM_API_KEY", "写剧本（大模型）", True),
    ("ARK_API_KEY", "出图 / 出视频 / 配音（火山方舟）", True),
    ("VOLC_TTS_TOKEN", "火山语音独立 token（可选）", False),
    ("FEISHU_SECRET", "飞书通知（可选）", False),
)
