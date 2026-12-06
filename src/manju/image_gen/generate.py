# -*- coding: utf-8 -*-
"""出图编排：一次生成（含重试/检查）与高清放大。

这是对外的主入口，把 comfy 客户端、提示词拼装、质检串起来。"""
import random
from pathlib import Path

from .. import config
from .checks import (check_image, head_is_cut)
from .comfy import (ComfyError, apply_lora, apply_prompt, build_sdxl_workflow, download_image, has_reference, is_alive, load_ipadapter_workflow, load_workflow, queue_prompt, set_reference_image, wait_for)
from .prompts_data import (STYLE_NEGATIVE)
from .prompts_parts import (_parse_size)


def generate_one(image_prompt, negative_prompt=None, seed=None, size=None,
                 workflow=None, out_path=None, max_retry=None, use_ref=False,
                 require_head=True, keep_seed_on_retry=False, ref_image=None):
    """生成一张合格图片，自动换 seed 重试。

    size 允许传 (宽, 高) 元组或 "宽x高" 字符串 —— 见 _parse_size。
    返回 (图片路径, 使用的 seed, 尝试次数)
    """
    if not is_alive():
        raise ComfyError(f"ComfyUI 没启动，请先在 {config.COMFY_HOST} 跑起来")

    if workflow is not None:
        wf = workflow
    elif getattr(config, "IMAGE_MODEL", "sd15") == "sdxl":
        # SDXL：用 SDXL 版 IP-Adapter（需先上传参考图，名字由上层传入）
        wf = build_sdxl_workflow(ref_image=ref_image)
    elif use_ref and has_reference():
        wf = load_ipadapter_workflow()
        if wf is None:
            wf = load_workflow()
        else:
            wf = set_reference_image(wf, "ref.png")
    else:
        wf = load_workflow()

    if negative_prompt is None:
        negative_prompt = STYLE_NEGATIVE
    W, H = _parse_size(size) or (config.image_gen_size()
                                 if getattr(config, "IMAGE_MODEL", "sd15") == "sdxl"
                                 else (config.IMAGE_DRAFT_W, config.IMAGE_DRAFT_H))

    retries = max_retry if max_retry is not None else config.IMAGE_MAX_RETRY
    base_seed = seed if seed is not None else random.randint(0, 2 ** 31 - 1)

    last_reason = ""
    for i in range(retries):
        # 有人物的镜头：重试时保持同一个 seed，只加强构图约束。
        # 否则 seed 一变，同一角色就换脸了（这是第 4 集换脸的原因）。
        if keep_seed_on_retry:
            use_seed = base_seed
            prompt_i = image_prompt
            if i > 0:
                prompt_i = (image_prompt +
                            ", (full head:1.25), head fully in frame, "
                            "wider framing, no cropping")
        else:
            use_seed = base_seed if i == 0 else base_seed + i * 7919
            prompt_i = image_prompt

        # 人物镜头永不换 seed：一致性比「切头」更重要。
        # 切头可以靠构图词缓解，换脸观众一眼就能看出来。

        w = apply_prompt(wf, prompt_i, negative_prompt, use_seed, W, H)
        # 角色 LoRA：COMFY_LORA 为空表示关闭（旁路掉工作流里那个节点，
        # 等价于从来没挂过 LoRA）。开关走设置页，改完立刻生效，见 apply_lora 的注释。
        w = apply_lora(w, getattr(config, "COMFY_LORA", ""),
                       getattr(config, "COMFY_LORA_STRENGTH", 0.8))
        try:
            pid, _ = queue_prompt(w)
            files = wait_for(pid)
        except Exception as exc:  # noqa: BLE001
            last_reason = repr(exc)
            continue

        target = out_path or Path(config.ASSETS_DIR) / (f"tmp_{use_seed}.png")
        download_image(files[0], target)

        ok, reason = check_image(target)
        if ok:
            # 再查一次「顶部切头」——SD1.5 常常把头顶画到画外
            cut, why = (False, '') if not require_head else head_is_cut(target)
            if not cut:
                return Path(target), use_seed, i + 1
            # 人物镜头：同 seed 已经试到第 4 次还切头，就带着切头收下，
            # 不能为了构图把脸换掉
            if keep_seed_on_retry and i >= 3:
                print(f"    [出图] 同 seed 仍切头（{why}），为保证人物一致直接采用")
                return Path(target), use_seed, i + 1
            reason = f"切头（{why}）"
            ok = False

        last_reason = reason
        Path(target).unlink(missing_ok=True)

    raise ComfyError(f"重试 {retries} 次仍不合格，最后一次原因：{last_reason}")

def upscale_hires(image_path, out_path=None, scale=1.5):
    """把合格图放大到成片尺寸（Lanczos + 锐化）。

    为什么不用 ComfyUI 的 hires fix：
        实测同 seed 同提示词，拉普拉斯方差（越大越锐）：
            单遍 832x1216           1549
            单遍 + Lanczos + 锐化 1.5 1844  ← 这个函数做的事
            hires fix denoise 0.55  1129
            hires fix denoise 0.45   855  ← 最糊
        hires fix 是「放大 latent 再低 denoise 重采样」，本质在软化的
        latent 上修补，接缝被抹平。写实照片可能看不出来，
        动漫线稿是高频硬边，一修就软；denoise 取 0.3 时还会出现
        彩虹色边（放大后的色度走样修不回来）。

    所以：单遍出图 → 这个函数放大+锐化，线比 hires fix 实得多，
    而且不占显存、1 秒完成。
    """
    from ..tts import ffmpeg_path
    import subprocess

    src = Path(image_path)
    dst = Path(out_path) if out_path else src.with_name(src.stem + "_hires.png")
    W, H = config.IMAGE_FINAL_W, config.IMAGE_FINAL_H

    # 锐化强度来自配置（默认 1.5，见 config.OUTPUT_UPSCALE_SHARPEN 的实测表）。
    # unsharp 参数：5x5 邻域、强度 k、阈值 0。
    # 阈值给 0 而不是常见的 2~3：动漫线稿的边是干净硬边，
    # 留阈值会把细线（发丝、衣纹）滤掉。
    k = float(getattr(config, "OUTPUT_UPSCALE_SHARPEN", 1.5) or 0)
    vf = f"scale={W}:{H}:flags=lanczos"
    if k > 0:
        vf += f",unsharp=5:5:{k:.2f}:5:5:0"

    # ffmpeg 不允许输入输出同一文件，先写临时文件再替换
    tmp = dst.with_name(dst.stem + "._tmp" + dst.suffix)
    cmd = [ffmpeg_path(), "-y", "-i", str(src),
           "-vf", vf, "-frames:v", "1",
           str(tmp)]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    if r.returncode != 0 or not tmp.exists():
        raise ComfyError(f'放大失败：{(r.stderr or "")[-300:]}')
    if tmp.resolve() != src.resolve():
        src.unlink(missing_ok=True)
    tmp.replace(dst)
    return dst
