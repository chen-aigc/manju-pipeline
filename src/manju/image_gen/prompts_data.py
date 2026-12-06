# -*- coding: utf-8 -*-
"""提示词素材表（纯常量，无逻辑）。

为什么单独一个文件：这里有几百行「风格前缀 / 光线 / 材质 /
中文→英文映射」的对照表。改文案的人只想改这些表，
不该被 ComfyUI 的 HTTP 代码干扰。"""



# 特写专用：只留脸/发/性别，不写服装。
# 写全身汉服时 SD 会忍不住画全身，特写就变成中景（#2/#13/#16/#38 都是这么废的）。
CHAR_FACE = {
    "林越":   "(male:1.4) 1boy black spiky hair, sharp eyes",
    "月白":   "1girl brown hair, gentle brown eyes, soft round face",
    "老者":   "1old man white hair, long beard, piercing eyes",
    "林越妻子": "1girl long black hair, arrogant eyes",
    "家丁甲": "1man brown hair",
}

# 角色固定外貌（英文），写进每张图的提示词开头，保证一致性
CHAR_LOOK = {
    "林越": ("(male:1.4), (black hair:1.5), (spiky hair:1.2), 1boy, "
             "masculine jaw, adam apple, flat chest, "
             "light jade green chinese hanfu robe, white inner collar, "
             "slender build, sharp eyes"),
    "老者": ("(white hair:1.3), (long beard:1.2), 1old man, black robe, "
             "sharp piercing eyes"),
    "林越妻子": ("1girl, long black hair, red ornate chinese dress, "
                 "arrogant expression"),
    "家丁甲": ("1man, brown servant clothes, laughing expression"),
    "系统": "floating blue holographic text, glowing",
    "月白": ("1girl, (brown hair:1.3), (long hair:1.1), "
              "hair tied with cloth string, (gentle brown eyes:1.2), "
              "soft round face, kind expression, beige hanfu, "
              "cross-collar robe, linen, pale skirt, cloth sash"),
    "月白2": "1girl, brown hair, ponytail",
}

# 双人同框专用：短句 + 位置绑定。
# SD1.5 处理多人时会把两段外观"混"成一个，
# 1girl 还会压过 1boy。所以这里用「谁在左、谁在右」把特征钉死，
# 并显式写 one male one female。
CHAR_LOOK_2P = {
    "林越":     "(male:1.3) 1boy black spiky hair jade green hanfu",
    "月白":     "1girl brown low ponytail beige hanfu",
    "老者":     "1old man white hair long beard black robe",
    "林越妻子": "1girl long black hair red dress",
    "家丁甲":   "1man brown servant clothes",
}

CHAR_SDXL = {
    "林越": "a young man with black spiky hair in jade green hanfu",
    "月白": "a young woman with brown ponytail in beige hanfu",
    "老者": "an old man with white hair and long beard in black robe",
    "林越妻子": "a woman with long black hair in red dress",
    "家丁甲": "a man in brown servant clothes",
}

# 统一收尾：强化空间层次和质感
CINEMA_SUFFIX = "dramatic lighting, detailed textures, depth of field"

CLOTH_WORDS = ("robe", "hanfu", "dress", "clothes", "garment", "shirt",
               "cloak", "coat", "armor", "sleeve")

# 颜色词：LLM 写的服装颜色经常和记忆里的设定冲突
COLOR_WORDS = (
    "blue", "red", "green", "black", "white", "yellow", "purple",
    "jade", "crimson", "scarlet", "azure", "golden", "silver",
    "brown", "grey", "gray", "pink", "orange",
)

COMP_SDXL = {
    "远景": "wide shot",
    "中景": "medium shot, waist up",
    "近景": "medium close-up, chest up",
    "特写": "close-up portrait, face fills the frame",
    "过肩": "over the shoulder shot",
    "空镜": "empty scene, no people",
    "死物": "close-up of objects, no people",
}

EMOTION_KEYS = {
    "怒": "angry expression, furrowed brows",
    "惊": "shocked expression, wide eyes",
    "哭": "crying, tears in eyes",
    # 「笑」原来定义了两遍（smiling, relaxed / smiling），后者生效。
    # 这里只保留实际生效的那个，行为不变。
    "笑": "smiling",
    "冷": "cold expression, narrowed eyes",
    "痛": "pained expression, gritted teeth",
    "惧": "fearful expression",
    "嘲": "sneering",
    "沉": "somber expression",
    "肃": "serious expression",
    "茫": "dazed expression",
    "狠": "fierce expression",
    "紧张": "tense expression",
    "震惊": "shocked expression, wide eyes",
    "愤怒": "angry expression, furrowed brows",
}

# 场景 → 光效（戏剧性光影的来源）
LIGHTING = [
    (("深夜", "夜里", "夜色", "月", "冷月"), "cold moonlight, blue rim light, deep shadows, chiaroscuro"),
    (("油灯", "烛", "火光", "篝火"), "warm candlelight, flickering glow, strong light and shadow contrast, chiaroscuro"),
    (("清晨", "黎明", "破晓", "晨雾"), "volumetric morning mist, god rays, soft backlight, hazy light shafts"),
    (("黄昏", "夕阳", "落日"), "golden hour backlight, long shadows, warm orange rim light"),
    (("雨", "湿", "水"), "rain-wet surfaces, reflective ground, moody overcast light"),
    (("雷", "闪", "电"), "dramatic lightning flash, hard edge lighting, high contrast"),
    (("大厅", "堂", "殿"), "interior dramatic lighting, shafts of light from high windows, dust motes"),
    (("破屋", "小屋", "屋"), "dim interior, single light source, strong falloff, vignette"),
    (("院", "庭院", "山", "林", "野"), "natural daylight, dappled light through leaves, atmospheric haze"),
]

MALE_SET = {"林越", "老者", "家丁甲"}

# 材质表现（特定环境下的质感）
MATERIALS = [
    (("剑", "断剑", "刀"), "weathered steel texture, rust patina, metallic specular highlight"),
    (("衣", "袍", "裳", "服"), "silk fabric sheen, fine embroidered pattern, cloth folds with soft shadows"),
    (("桌", "木", "门", "窗", "梁"), "aged wood grain texture, worn edges, matte surface"),
    (("墙", "石", "砖", "路"), "rough stone texture, cracks and moss, weathered surface"),
    (("灯笼", "灯", "烛"), "paper lantern translucency, warm subsurface glow"),
    (("饼", "碗", "陶"), "coarse ceramic texture, glazed highlights"),
    (("雾",), "volumetric fog layers, soft edge falloff"),
]

MAX_WORDS = 62      # 约 60 token，留出安全余量（CLIP 上限 77）

NEGATIVE_COMPACT = (
    "cropped head, face cut off, out of frame, "
    "scythe, curved blade, sickle, "
    "2girls, multiple people, crowd, "
    "white hair, silver hair, "
    "photo, photorealistic, 3d, "
    "watermark, text, signature, logo, "
    "extra hands, bad anatomy, extra fingers, "
    "lowres, blurry, worst quality, low quality"
)

NEG_SDXL = (
    "lowres, bad anatomy, bad hands, extra fingers, deformed face, "
    "watermark, text, signature, logo, "
    "photo, photorealistic, 3d render, "
    "japanese room, tatami, shoji screen, torii, japanese shrine gate, "
    "modern room, modern furniture, bed, mattress, sofa, tiled floor, glass window, "
    "extra person, three people, crowd, multiple views"
)

SCENE_SDXL = (
    ("破屋屋内", "inside an old chinese room, mud walls, wooden beams, paper window, low wooden table"),
    ("屋内", "inside an old chinese room, mud walls, wooden beams, paper window"),
    ("院门内", "inside a chinese courtyard, stone paved ground, wooden gate behind, snow on the ground"),
    ("院门外", "outside a chinese courtyard gate at night, wooden gate, stone steps, snow covered ground"),
    ("院", "a chinese courtyard, stone wall, wooden gate"),
    ("塔内", "inside a ruined stone pagoda, wooden beams, dust in the air"),
    ("塔", "a ruined stone pagoda, cracked walls, rubble"),
    ("街", "an ancient chinese street, wooden shops, stone road"),
    ("林", "a dense forest, tall trees, mist"),
    ("山", "mountain ridge, rocky cliff, distant peaks"),
)

STYLE_NEGATIVE = ("photo, photorealistic, realistic, 3d render, "
                  "real person, human photo, portrait photo, "
                  "watermark, text, logo, signature, username, "
                  "kanji, chinese characters, japanese text, letters, words, "
                  "stamp, seal, emblem, banner, subtitle, "
                  "collage, multiple views, split image, grid, "
                  "lowres, blurry, bad anatomy, bad hands, extra fingers, "
                  "worst quality, low quality, cropped head, out of frame, face cut off, "
                  "head out of frame, top of head cropped, cut off at top, missing head, "
                  "scythe, curved blade, sickle, hook sword, polearm, "
                  "dark dull clothes, all black clothing, overly dark, underexposed, "
                  "off center subject, subject at edge of frame, tiny figure, "
                  "extra hands, extra arms, three hands, multiple limbs, "
                  "fused fingers, malformed hands, deformed face, "
                  "plain background, empty background, solid color background, "
                  "flat lighting, dull colors, low contrast, no shadows, "
                  "low detail, blurry textures, washed out")

# 画风整句翻译表（中文 → 干净英文）
#
# 为什么不能只靠 ZH_MAP 逐词替换：
#   逐词会把「宣纸质感」翻成 rice paper texture、「笔触」翻成 brush strokes，
#   模型会照字面去画纹理 —— 实测整张图糊成满屏纸纹颗粒，人物细节全被盖住。
#   画风这种「整体感觉」必须整句给，给的是美术方向，不是材质清单。
#
# 只收常用组合；没命中的走 ZH_MAP 逐词翻译，再不行用 IMAGE_STYLE_SUFFIX_EN。
STYLE_PHRASE_MAP = {
    '中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，低饱和浅灰调':
        'chinese ink painting style, soft muted colors, clean lineart, '
        'minimalist background',
    '中国水墨画风格':
        'chinese ink painting style, soft muted colors, clean lineart',
    '水墨风格': 'chinese ink painting style, soft muted colors',
    '古风': 'ancient chinese style, traditional hanfu, soft lighting',
    '日系动漫': 'japanese anime style, clean lineart, vibrant colors',
}

# 强制动漫风格的前缀与负向词（SD1.5 基础模型偏写实，必须显式压制）
STYLE_PREFIX = "masterpiece, best quality, anime style, "

# SDXL（Animagine 系）需要它自己的质量词；
# 实测加 flat lighting / cel shading / clean lineart 会变成平涂版画，千万别加。
STYLE_PREFIX_SDXL = ("masterpiece, best quality, very aesthetic, absurdres, "
                     "anime style, ")

# 风格锚定：整集用同一串，压住画风漂移。
# ⚠ 不要写 flat lighting / cel shading / clean lineart ——
#   实测会把 SDXL 推成平涂版画，比 SD1.5 还差。
# 锚定要「正面受光 + 清晰面部」，否则 SDXL 会画成背光剪影。
# 禁用词（实测都变差）：
#   anime screencap / film still  → 远景剪影
#   muted natural colors          → 整体灰暗
#   flat lighting / cel shading   → 平涂版画
STYLE_TAIL_SDXL = ("2d anime illustration, consistent art style, "
                   "detailed shading, clean colors, "
                   "faces clearly lit, soft key light, sharp focus")

# 中文 → 英文的常用词映射（SD1.5 不认中文）
#
# 注意：这个字典是分几次追加的，有 15 个键定义了两次（少年/少女/大厅/清晨/
# 月光/特写/中景/全景/断剑/剑/黑袍/庭院/男子/女子/笑）。
# Python 的语义是「后出现的覆盖前面的」，所以实际生效的是后面那批：
#     少年: young man      → teenage boy      （后者生效）
#     大厅: hall           → grand hall       （后者生效）
#     清晨: morning        → dawn             （后者生效）
# 行为是确定的，不影响功能；但要改翻译时**记得改后面那个**，改前面没用。
#
# （试过自动去重，但同一行里多个键值对的删除区间很容易算错，
#   改坏了语法反而更麻烦，所以保留原样 + 这段说明。）
ZH_MAP = {
    '夜晚': 'night', '白天': 'day', '清晨': 'dawn',
    '黄昏': 'dusk', '少年': 'teenage boy', '少女': 'teenage girl',
    '男子': 'man', '女子': 'woman', '老者': 'old man',
    '黑发': 'black hair', '白发': 'white hair', '长发': 'long hair',
    '短发': 'short hair', '古装': 'ancient chinese costume', '长衫': 'hanfu robe',
    '黑袍': 'black robe', '庭院': 'courtyard', '大厅': 'grand hall',
    '街道': 'street', '仓库': 'warehouse', '剑': 'sword',
    '断剑': 'broken sword', '灯笼': 'lantern', '特写': 'close-up',
    '中景': 'medium shot', '全景': 'wide shot', '电影感': 'cinematic',
    '月光': 'moonlight', '灯光': 'lighting', '眼神': 'eyes',
    '坚定': 'determined', '惊讶': 'surprised', '青色': 'blue-green',
    '清瘦': 'slender', '倔强': 'determined', '红衣': 'red dress',
    '华服': 'ornate dress', '长须': 'long beard', '负手': 'hands behind back',
    '烛火': 'candlelight', '油灯': 'oil lamp', '破旧': 'dilapidated',
    '小屋': 'small room', '门口': 'doorway', '家丁': 'servant',
    '锈迹': 'rusty', '惊愕': 'shocked', '震惊': 'astonished',
    '低头': 'looking down', '擦拭': 'wiping', '紧握': 'gripping',
    '笑': 'laughing', '薄雾': 'mist', '仙山': 'immortal mountain',
    '楼阁': 'pavilion', '青石板': 'stone path', '布': 'cloth',
    '桌': 'table', '剪影': 'silhouette', '光晕': 'glow',
    '蓝': 'blue', '光效': 'light effect', '科技感': 'tech effect',
    '暗调': 'dark tone', '虚化': 'blurred', '人影': 'figures',
    '夜色': 'night', '深夜': 'late night', '冷': 'cold',

    # ---------- 画风词（2026-11-27 补）----------
    # 为什么单独补这一组：
    #   config.IMAGE_STYLE_SUFFIX 默认是一整串中文画风描述
    #   （「中国水墨画风格，宣纸质感，水墨笔触明显，写意留白，低饱和浅灰调」）。
    #   SD1.5 模式靠 hanfuSong LoRA 出风格，这串中文翻不翻都影响不大；
    #   但 SDXL 模式没有对应 LoRA，画风全靠提示词 ——
    #   中文喂进去 SDXL 只会得到噪声 token，实测画面变成红绿撞色的色块风。
    #   所以这些词必须能翻译成英文。
    '中国水墨画风格': 'chinese ink painting style',
    '水墨画': 'ink painting', '水墨': 'ink wash',
    '宣纸质感': 'rice paper texture', '宣纸': 'rice paper',
    '水墨笔触': 'ink brush strokes', '笔触': 'brush strokes',
    '写意': 'freehand brushwork', '留白': 'negative space',
    '低饱和': 'low saturation', '浅灰调': 'light grey tone',
    '浅灰': 'light grey', '古风': 'ancient chinese style',
    '国风': 'traditional chinese style', '工笔': 'gongbi fine brushwork',
    '写实': 'realistic', '照片级': 'photorealistic',
    '插画': 'illustration', '厚涂': 'thick painting',
    '柔光': 'soft light', '逆光': 'backlight',
}
