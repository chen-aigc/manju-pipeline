# -*- coding: utf-8 -*-
"""图像生成模块（对外 API 与拆分前完全一致）。

内部按依赖分成 6 个文件：素材表 / 文本零件 / 拼装 / ComfyUI 客户端 /
质检 / 编排。这里是转发层 —— 外面继续 `from manju.image_gen import X`，
不用关心 X 现在住在哪个文件里。
"""
from .prompts_data import (  # noqa: F401
    CHAR_FACE,
    CHAR_LOOK,
    CHAR_LOOK_2P,
    CHAR_SDXL,
    CINEMA_SUFFIX,
    CLOTH_WORDS,
    COLOR_WORDS,
    COMP_SDXL,
    EMOTION_KEYS,
    LIGHTING,
    MALE_SET,
    MATERIALS,
    MAX_WORDS,
    NEGATIVE_COMPACT,
    NEG_SDXL,
    SCENE_SDXL,
    STYLE_NEGATIVE,
    STYLE_PHRASE_MAP,
    STYLE_PREFIX,
    STYLE_PREFIX_SDXL,
    STYLE_TAIL_SDXL,
    ZH_MAP,
)
from .prompts_parts import (  # noqa: F401
    _clean,
    _infer_emotion,
    _light_sdxl,
    _match,
    _max_words,
    _parse_size,
    _scene_sdxl,
    _short_light,
    _strip_conflicting_color,
    character_look,
    list_char_refs,
    model_for_shot,
    ref_image_for_shot,
    translate_style,
    zh_to_en,
)
from .prompts_build import (  # noqa: F401
    build_prompts,
    build_prompts_model,
    build_prompts_sdxl,
)
from .comfy import (  # noqa: F401
    ComfyError,
    _get,
    _post,
    apply_lora,
    apply_prompt,
    build_sdxl_workflow,
    download_image,
    find_nodes,
    has_reference,
    is_alive,
    load_ipadapter_workflow,
    load_workflow,
    queue_prompt,
    set_input,
    set_reference_image,
    upload_reference,
    wait_for,
)
from .checks import (  # noqa: F401
    check_image,
    head_is_cut,
)
from .generate import (  # noqa: F401
    generate_one,
    upscale_hires,
)
