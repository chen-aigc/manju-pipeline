# -*- coding: utf-8 -*-
"""ComfyUI 客户端：连接检测、工作流改写、上传参考图、排队、等结果、下载。

这一层只跟 ComfyUI 的 HTTP API 打交道，不关心提示词内容。
改接口地址/协议找这里；改画风不要来这里。"""
import copy
import json
import random
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .. import config


class ComfyError(Exception):
    pass

# --------------------------------------------------------------------------
# 基础 HTTP
# --------------------------------------------------------------------------
def _get(path, timeout=10):
    url = config.COMFY_HOST.rstrip("/") + path
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))

def _post(path, payload, timeout=30):
    url = config.COMFY_HOST.rstrip("/") + path
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))

def apply_lora(workflow, lora_name=None, strength=None):
    """按配置挂载 / 旁路 ComfyUI 工作流里的角色 LoRA。

    Args:
        workflow:  workflow dict（会被 deepcopy，不改原对象）
        lora_name: LoRA 文件名（如 "yuebai_v1.safetensors"）。
                   空 / None 表示**关闭**：把 LoraLoader 节点旁路掉。
        strength:  model/clip 强度，默认 0.8。实测 0.7~0.9 之间比较稳；
                   超过 1.0 容易把画风也一起拉歪。

    Returns:
        处理后的 workflow（新对象）
    """
    wf = copy.deepcopy(workflow)
    lora_nodes = find_nodes(wf, "LoraLoader")
    if not lora_nodes:
        # SDXL 工作流没有 LoraLoader 节点 —— 不是错误，直接返回
        return wf

    name = str(lora_name or "").strip()

    # ---------------- 关闭：旁路 ----------------
    if not name:
        for nid in lora_nodes:
            node = wf.get(nid) or {}
            src = node.get("inputs") or {}
            # 记住这个 LoRA 节点的上游（model / clip 两个出口的来源）
            up_model = src.get("model")
            up_clip = src.get("clip")
            # 把所有下游对 [nid, 0] / [nid, 1] 的引用替换成上游
            for other_id, other in list(wf.items()):
                if other_id == nid or not isinstance(other, dict):
                    continue
                inputs = other.get("inputs")
                if not isinstance(inputs, dict):
                    continue
                for key, val in list(inputs.items()):
                    if not (isinstance(val, list) and len(val) == 2
                            and str(val[0]) == str(nid)):
                        continue
                    slot = val[1]
                    if slot == 0 and up_model:
                        inputs[key] = list(up_model)
                    elif slot == 1 and up_clip:
                        inputs[key] = list(up_clip)
            wf.pop(nid, None)
        return wf

    # ---------------- 开启：写入名字和强度 ----------------
    try:
        st = float(strength) if strength is not None else 0.8
    except (TypeError, ValueError):
        st = 0.8
    st = max(0.0, min(1.5, st))       # 超过 1.5 基本等于毁图，夹一下

    for nid in lora_nodes:
        set_input(wf, nid, "lora_name", name)
        set_input(wf, nid, "strength_model", st)
        set_input(wf, nid, "strength_clip", st)
    return wf

def apply_prompt(workflow, positive, negative=None, seed=None, width=None, height=None):
    """把提示词 / seed / 尺寸写进工作流。

    只认标准节点：
        CLIPTextEncode（正向/反向靠位置区分）
        KSampler（seed）
        EmptyLatentImage（宽高）
    """
    wf = copy.deepcopy(workflow)

    # --- 找 KSampler，写 seed
    samplers = find_nodes(wf, "KSampler")
    if not samplers:
        raise ComfyError("工作流里没有 KSampler 节点")
    if seed is not None:
        for nid in samplers:
            set_input(wf, nid, "seed", int(seed))
            # 固定 seed 后关闭 randomize 行为
            set_input(wf, nid, "control_after_generate", "fixed")

    # --- 尺寸
    latents = find_nodes(wf, "EmptyLatentImage")
    if latents and (width and height):
        for nid in latents:
            set_input(wf, nid, "width", int(width))
            set_input(wf, nid, "height", int(height))

    # --- 文本：按 KSampler 的 positive / negative 引用定位
    if samplers:
        ks = wf[samplers[0]].get("inputs", {})
        pos_ref = ks.get("positive")
        neg_ref = ks.get("negative")

        def _ref_id(ref):
            if isinstance(ref, list) and ref:
                return str(ref[0])
            return None

        pid, nid_ = _ref_id(pos_ref), _ref_id(neg_ref)
        if pid and pid in wf and positive:
            set_input(wf, pid, "text", positive)
        if nid_ and nid_ in wf and negative is not None:
            set_input(wf, nid_, "text", negative)
    return wf

def build_sdxl_workflow(ckpt=None, ref_image=None):
    """SDXL 工作流（代码内构造，不依赖 assets 里的 json）。

    与 SD1.5 的差别：
      · 不挂 hanfuSong LoRA（那是 SD1.5 的，SDXL 用不了）
      · 可选挂 IP-Adapter（SDXL 版，用于角色一致性）
      · ref_image 为 str：单人镜，用 IPAdapterAdvanced
      · ref_image 为 list（2 张）：双人镜，用 ImageBatch + IPAdapterBatch
      · weight 见 config.SDXL_IPADAPTER_WEIGHT
      · 尺寸 768×1344（9:16 附近，64 的倍数）
    """
    ckpt = ckpt or getattr(config, "SDXL_CKPT", "animagine-xl-4.0.safetensors")
    steps = int(getattr(config, "SDXL_STEPS", 26))
    cfg = float(getattr(config, "SDXL_CFG", 6.0))
    # ⚠ 不能用 config.image_gen_size()：那个会跟随 IMAGE_MODEL，
    #   在 sd15 模式下会返回 720×1280，SDXL 用这个尺寸会崩。
    if getattr(config, "IMAGE_GEN_SIZE", "draft") == "final":
        w, h = (getattr(config, "SDXL_FINAL_W", 832),
                getattr(config, "SDXL_FINAL_H", 1472))
    else:
        w, h = (getattr(config, "SDXL_DRAFT_W", 768),
                getattr(config, "SDXL_DRAFT_H", 1344))
    wf = {
        "4": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": "", "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode",
              "inputs": {"vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "manju_xl", "images": ["8", 0]}},
    }

    model_ref = ["4", 0]
    refs = []
    if isinstance(ref_image, (list, tuple)):
        refs = [r for r in ref_image if r]
    elif ref_image:
        refs = [ref_image]

    if refs:
        # IP-Adapter SDXL：模型 → 参考图 → 融合，再进 KSampler
        wf["10"] = {"class_type": "IPAdapterModelLoader",
                    "inputs": {"ipadapter_file": getattr(
                        config, "SDXL_IPADAPTER",
                        "ip-adapter-plus_sdxl_vit-h.safetensors")}}
        wf["11"] = {"class_type": "CLIPVisionLoader",
                    "inputs": {"clip_name": getattr(
                        config, "SDXL_CLIP_VISION",
                        "CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors")}}

        # 逐个加载参考图
        img_refs = []
        for k, r in enumerate(refs):
            nid = str(20 + k)
            wf[nid] = {"class_type": "LoadImage",
                       "inputs": {"image": r, "upload": "image"}}
            img_refs.append([nid, 0])

        base_w = float(getattr(config, "SDXL_IPADAPTER_WEIGHT", 0.75))

        if len(img_refs) == 1:
            # 单人：常规 IPAdapterAdvanced
            wf["13"] = {"class_type": "IPAdapterAdvanced",
                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "combine_embeds": "concat",
                                   "start_at": 0.0,
                                   "end_at": float(getattr(
                                       config, "SDXL_IPADAPTER_END_AT", 0.65)),
                                   "embeds_scaling": "V only",
                                   "model": ["4", 0],
                                   "ipadapter": ["10", 0],
                                   "image": img_refs[0],
                                   "clip_vision": ["11", 0]}}
            model_ref = ["13", 0]
        else:
            # 双人：ImageBatch 合并两张参考图，再用 IPAdapterBatch
            wf["30"] = {"class_type": "ImageBatch",
                        "inputs": {"image1": img_refs[0],
                                   "image2": img_refs[1]}}
            wf["13"] = {"class_type": "IPAdapterBatch",
                        "inputs": {"weight": base_w,
                                   "weight_type": "linear",
                                   "start_at": 0.0,
                                   "end_at": float(getattr(
                                       config, "SDXL_IPADAPTER_END_AT", 0.65)),
                                   "embeds_scaling": "V only",
                                   "encode_batch_size": 2,
                                   "model": ["4", 0],
                                   "ipadapter": ["10", 0],
                                   "image": ["30", 0],
                                   "clip_vision": ["11", 0]}}
            model_ref = ["13", 0]

    wf["3"] = {"class_type": "KSampler",
               "inputs": {"seed": 123456789, "steps": steps, "cfg": cfg,
                          "sampler_name": "dpmpp_2m", "scheduler": "karras",
                          "denoise": 1.0, "model": model_ref,
                          "positive": ["6", 0], "negative": ["7", 0],
                          "latent_image": ["5", 0]}}

    # ---------- 高清修复（hires fix）----------
    # 两遍出图的第二遍：
    #   第一遍的 latent → LatentUpscaleBy 放大 → 用低 denoise 再采一次
    # 为什么值得多花 50 秒：
    #   直接把 832x1216 拉大到 1080p，多出来的像素是插值出来的（糊）；
    #   而 latent 放大后再重采样，模型是「照着放大的构图重新画一遍」，
    #   衣服纹理、头发丝、雪花这些细节会真的补出来。
    # denoise 取 0.45：再低补不出细节，再高会把原构图改掉（等于重画）。
    if getattr(config, "SDXL_HIRES", False):
        hires_steps = int(getattr(config, "SDXL_HIRES_STEPS", 20))
        hires_cfg = float(getattr(config, "SDXL_HIRES_CFG", 6.0))
        hires_denoise = float(getattr(config, "SDXL_HIRES_DENOISE", 0.45))
        hires_scale = float(getattr(config, "SDXL_HIRES_SCALE", 1.5))

        # nearest-exact 保住像素边界，比 bicubic 更适合放大 latent
        wf["10"] = {"class_type": "LatentUpscaleBy",
                    "inputs": {"samples": ["3", 0],
                               "scale_by": hires_scale,
                               "upscale_method": "nearest-exact"}}
        # 第二遍沿用同一个 model（挂了 IP-Adapter 的话一起沿用，
        # 否则放大阶段人物特征会漂）
        wf["11"] = {"class_type": "KSampler",
                    "inputs": {"seed": 123456789,        # apply_prompt 会覆盖
                               "steps": hires_steps, "cfg": hires_cfg,
                               "sampler_name": "dpmpp_2m",
                               "scheduler": "karras",
                               "denoise": hires_denoise, "model": model_ref,
                               "positive": ["6", 0], "negative": ["7", 0],
                               "latent_image": ["10", 0]}}
        # VAEDecode 改为接第二遍的结果
        wf["8"]["inputs"]["samples"] = ["11", 0]
    else:
        wf["8"]["inputs"]["samples"] = ["3", 0]
    return wf

def download_image(image_info, save_to):
    """从 ComfyUI 取回图片。"""
    q = urllib.parse.urlencode({
        "filename": image_info.get("filename", ""),
        "subfolder": image_info.get("subfolder", ""),
        "type": image_info.get("type", "output"),
    })
    url = config.COMFY_HOST.rstrip("/") + "/view?" + q
    save_to = Path(save_to)
    save_to.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as resp:
        save_to.write_bytes(resp.read())
    return save_to

def find_nodes(workflow, class_type):
    """按 class_type 找出所有节点 id。"""
    return [nid for nid, node in workflow.items()
            if node.get("class_type") == class_type]

def has_reference():
    """检查 ComfyUI 里有没有 ref.png。"""
    try:
        data = _get("/object_info/LoadImage", timeout=10)
        files = data["LoadImage"]["input"]["required"]["image"][0]
        return "ref.png" in files
    except Exception:  # noqa: BLE001
        return False

def is_alive():
    try:
        _get("/system_stats", timeout=5)
        return True
    except Exception:  # noqa: BLE001
        return False

# --------------------------------------------------------------------------
# 生成
# --------------------------------------------------------------------------
def load_ipadapter_workflow(path=None):
    """加载带 IP-Adapter 的工作流。"""
    p = Path(path or (Path(config.ASSETS_DIR) / "workflow_ipadapter.json"))
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))

# --------------------------------------------------------------------------
# 工作流模板操作
# --------------------------------------------------------------------------
def load_workflow(path=None):
    p = Path(path or config.COMFY_WORKFLOW)
    if not p.exists():
        raise ComfyError(
            f"找不到 ComfyUI 工作流文件：{p}\n请在 ComfyUI 里搭好工作流，用「保存(API格式)」导出，放到这个路径。")
    return json.loads(p.read_text(encoding="utf-8"))

def queue_prompt(workflow, client_id=None):
    """把 workflow 提交给 ComfyUI，返回 prompt_id。

    Args:
        workflow: 完整 workflow dict
        client_id: 可选，用于 /history 查询时的会话标识

    Returns:
        prompt_id（字符串），后面用它轮询出图结果。

    Raises:
        ComfyError: 提交失败（ComfyUI 没起、workflow 不合法等）。
    """
    client_id = client_id or str(uuid.uuid4())
    resp = _post("/prompt", {"prompt": workflow, "client_id": client_id})
    return resp.get("prompt_id"), client_id

def set_input(workflow, node_id, key, value):
    """改 ComfyUI workflow 里某个节点的输入值。

        workflow 是一层套一层的 dict，按 (节点 id, key) 定位到具体参数。
        典型用法：set_input(wf, "6", "text", "古风少女，雪夜，水墨")

    Args:
        workflow: workflow dict（原地修改）
        node_id:  节点 id（字符串）
        key:      参数名
        value:    新值
    """
    workflow[node_id].setdefault("inputs", {})[key] = value

def set_reference_image(workflow, ref_name):
    """把 LoadImage 节点的图片设成参考图。"""
    for nid in find_nodes(workflow, "LoadImage"):
        set_input(workflow, nid, "image", ref_name)
    return workflow

def upload_reference(src_path, name="ref.png"):
    """把参考图（定妆照）上传到 ComfyUI 的 input 目录。

    ComfyUI 的 LoadImage 只能读它自己 input 目录里的文件，
    所以每次换角色都要重新上传，覆盖同名文件即可。
    """
    src = Path(src_path)
    if not src.exists():
        raise ComfyError(f"参考图不存在：{src}")

    import mimetypes
    boundary = f"----manju{random.randint(10 ** 8, 10 ** 9)}"
    ctype = mimetypes.guess_type(src.name)[0] or "image/png"
    data = src.read_bytes()

    body = b""
    body += ("--%s\r\n" % boundary).encode()
    body += (f'Content-Disposition: form-data; name="image"; filename="{name}"\r\n').encode()
    body += ("Content-Type: %s\r\n\r\n" % ctype).encode()
    body += data + b"\r\n"
    body += ("--%s\r\n" % boundary).encode()
    body += b'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
    body += ("--%s--\r\n" % boundary).encode()

    url = config.COMFY_HOST.rstrip("/") + "/upload/image"
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type",
                   f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            info = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001
        raise ComfyError(f"上传参考图失败：{exc}") from exc

    return info.get("name") or name

def wait_for(history_id, timeout=300, interval=1.5):
    """轮询直到出图。"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            h = _get(f"/history/{history_id}", timeout=10)
            if history_id in h:
                entry = h[history_id]
                outs = entry.get("outputs", {})
                files = []
                for node_out in outs.values():
                    for img in node_out.get("images", []):
                        files.append(img)
                if files:
                    return files
                # 有状态说明失败
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    raise ComfyError(f"ComfyUI 执行报错：{status}")
        except ComfyError:
            raise
        except Exception:  # noqa: BLE001
            pass
        time.sleep(interval)
    raise ComfyError(f"等待出图超时（{timeout}s）")
