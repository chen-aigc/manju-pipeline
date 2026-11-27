# -*- coding: utf-8 -*-
"""给插件体系加 3d / radio 两类能力。

改动：
    base.py      → 加 Scene3DProvider / Scene3DResult
                   RadioProvider / RadioResult
    registry.py  → KINDS / CONFIG_KEYS 加两项

设计原则（和其他 7 类完全一致）：
    - 统一签名
    - available() 判断可用性
    - 不可用时编排层走降级链
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

changes = []

# ================================================================
# 1. base.py 加两个基类
# ================================================================
P_BASE = r'D:\deepseek文件区\manju\src\manju\plugins\base.py'
t = io.open(P_BASE, encoding='utf-8').read()
orig = len(t)

NEW_BASE = '''

# ================================================================ 3D
@dataclass
class Scene3DResult:
    """3D 渲染结果。"""
    video: Optional[Path] = None        # 渲染出的视频（或 PNG 序列的目录）
    frames_dir: Optional[Path] = None   # 透明背景 PNG 序列目录
    duration: float = 0.0
    cost: Cost = field(default_factory=Cost.zero)
    data: Dict[str, Any] = field(default_factory=dict)


class Scene3DProvider(BaseProvider):
    """3D 场景渲染（video 环节的一种特殊实现）。

    统一签名：
        render(scene, camera, spec, out_dir) -> Scene3DResult

    实现类：
        blender     本地 Blender（blender --background）
        unreal      本地 Unreal Engine（未实现）
        placeholder 占位（纯色 / 雪花屏，用于验证管线）
    """

    @abstractmethod
    def render(self, scene, camera, spec, out_dir) -> Scene3DResult:
        """渲染一段 3D 视频。

        Args:
            scene:   SceneAsset（来自 core.extensions）
            camera:  CameraPath（来自 core.extensions）
            spec:    RenderSpec（来自 core.extensions）
            out_dir: 输出目录

        Returns:
            Scene3DResult
        """

    def list_scenes(self, scenes_dir):
        """列出该渲染器支持的场景。"""
        return []

    def supported_engines(self):
        """支持的渲染引擎名。"""
        return []


# ================================================================ 电台
@dataclass
class RadioResult:
    """电台渲染结果。"""
    audio: Optional[Path] = None        # 输出音频（mp3/wav）
    subtitle: Optional[Path] = None     # 字幕（srt）
    duration: float = 0.0
    cost: Cost = field(default_factory=Cost.zero)
    segments: List[Dict[str, Any]] = field(default_factory=list)


class RadioProvider(BaseProvider):
    """电台节目渲染。

    统一签名：
        render(script, out_dir) -> RadioResult

    与视频管线的区别：
        只需要 TTS + BGM + 混音，不需要图像和视频帧。

    实现类：
        simple    TTS 逐段生成 + ffmpeg 混音（当前实现）
        manual    只导出脚本清单，人工剪
    """

    @abstractmethod
    def render(self, script, out_dir) -> RadioResult:
        """渲染电台节目。

        Args:
            script:  RadioScript（来自 core.extensions）
            out_dir: 输出目录

        Returns:
            RadioResult
        """
'''

# 找到最后一个 class 定义的结尾，追加
t = t.rstrip() + '\n' + NEW_BASE
io.open(P_BASE, 'w', encoding='utf-8').write(t)
print("base.py: %d -> %d 行" % (orig, len(t)))
changes.append("base.py 加 Scene3DProvider / RadioProvider")

# ================================================================
# 2. registry.py 注册新类型
# ================================================================
P_REG = r'D:\deepseek文件区\manju\src\manju\plugins\registry.py'
t2 = io.open(P_REG, encoding='utf-8').read()
orig2 = len(t2)

OLD_KINDS = '''KINDS = {
    "script": base.ScriptProvider,
    "image": base.ImageProvider,
    "video": base.VideoProvider,
    "tts": base.TTSProvider,
    "bgm": base.BGMProvider,
    "edit": base.EditProvider,
    "log": base.LogProvider,
}'''

NEW_KINDS = '''KINDS = {
    "script": base.ScriptProvider,
    "image": base.ImageProvider,
    "video": base.VideoProvider,
    "tts": base.TTSProvider,
    "bgm": base.BGMProvider,
    "edit": base.EditProvider,
    "log": base.LogProvider,
    # 扩展能力（可选环节，不影响主流程）
    "scene3d": base.Scene3DProvider,
    "radio": base.RadioProvider,
}'''

if OLD_KINDS in t2:
    t2 = t2.replace(OLD_KINDS, NEW_KINDS, 1)
    changes.append("registry.KINDS 加 scene3d / radio")
else:
    print("⚠️ registry.py 里没找到 KINDS 定义")

OLD_KEYS = '''CONFIG_KEYS = {
    "script": "SCRIPT_PROVIDER",
    "image": "IMAGE_PROVIDER",
    "video": "VIDEO_PROVIDER",
    "tts": "TTS_PROVIDER",
    "bgm": "BGM_PROVIDER",
    "edit": "EDIT_PROVIDER",
    "log": "LOG_PROVIDER",
}'''

NEW_KEYS = '''CONFIG_KEYS = {
    "script": "SCRIPT_PROVIDER",
    "image": "IMAGE_PROVIDER",
    "video": "VIDEO_PROVIDER",
    "tts": "TTS_PROVIDER",
    "bgm": "BGM_PROVIDER",
    "edit": "EDIT_PROVIDER",
    "log": "LOG_PROVIDER",
    "scene3d": "SCENE3D_PROVIDER",
    "radio": "RADIO_PROVIDER",
}'''

if OLD_KEYS in t2:
    t2 = t2.replace(OLD_KEYS, NEW_KEYS, 1)
    changes.append("registry.CONFIG_KEYS 加 SCENE3D / RADIO")
else:
    print("⚠️ registry.py 里没找到 CONFIG_KEYS 定义")

io.open(P_REG, 'w', encoding='utf-8').write(t2)
print("registry.py: %d -> %d 行" % (orig2, len(t2)))

print()
print("修改:")
for c in changes:
    print("  -", c)
