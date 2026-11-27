# -*- coding: utf-8 -*-
"""集成测试：验证熔断真的能在出图阶段起作用。

做法：
    直接构造 Orchestrator，把 image provider 换成一个「必定失败」的假插件，
    把阈值调到 3，然后跑出图阶段。预期：第 3 次失败时抛 CircuitOpen。

为什么不用真接口：
    真接口失败一次就是真花钱/真欠费，测试不能这么干。
    假插件只做一件事——抛异常，能完整走一遍熔断路径。
"""
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

import shutil

TMP = Path(tempfile.mkdtemp(prefix="manju_cb_"))
PROJ = TMP / "项目"
CH = PROJ / "chapter_001"
CH.mkdir(parents=True)

# 造一个最小剧本：5 个镜头
import json

script = {
    "title": "熔断测试",
    "summary": "",
    "shots": [
        {
            "index": i,
            "shot_type": "中景",
            "characters": [],
            "scene": "",
            "act": "站着",
            "narration": f"第{i}镜",
            "lines": [],
            "image_prompt": "a person standing",
            "image_prompt_en": "a person standing",
        }
        for i in range(1, 6)
    ],
}
(CH / "script.json").write_text(
    json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")

from manju import config

# 阈值调到 3，方便快速触发
config.CIRCUIT_MAX_FAILS = 3
config.CIRCUIT_MAX_COST_YUAN = 0
config.STRICT_MODE = False

from manju.core import orchestrator as orc_mod
from manju.core.circuit import CircuitOpen


class AlwaysFailProvider:
    """必定失败的假出图插件。"""

    name = "always_fail"
    model_name = "test-model"

    def __init__(self):
        self.config = {}
        self.calls = 0

    def available(self):
        return True

    def bind(self, *a, **kw):
        pass

    def generate(self, pos, neg, seed, size, **kw):
        self.calls += 1
        raise RuntimeError("模拟失败：余额不足（HTTP 402）")


print("=" * 66)
print("熔断集成测试")
print("=" * 66)
print("  临时项目:", PROJ)
print("  阈值: 连续失败 %d 次触发" % config.CIRCUIT_MAX_FAILS)
print()

fake = AlwaysFailProvider()

o = orc_mod.Orchestrator(
    "项目", 1,
    source_text="",
    target_shots=5,
    project_dir=PROJ,
)
# 把出图插件换成假的
o.p = lambda kind: fake if kind == "image" else _real_p(o, kind)
_real_p = orc_mod.Orchestrator.p

triggered = False
err = ""
try:
    o._stage_image(script)
    print("  ❌ 没有触发熔断（跑了 %d 次都没停）" % fake.calls)
except CircuitOpen as e:
    triggered = True
    err = str(e)
    print("  ✅ 触发熔断")
    print("     原因: %s" % err[:100])
    print("     实际调用 provider 次数: %d（期望 3）" % fake.calls)
except Exception as e:
    print("  ⚠️ 抛了别的异常: %r" % e)

print()
print("=" * 66)
# 注意：AlwaysFailProvider 在 generate 里抛异常，但真正的成本记账
# 发生在 generate 成功之后。所以这里只验证"连续失败会中止"。

if triggered and fake.calls <= config.CIRCUIT_MAX_FAILS + 1:
    print("✅ 集成测试通过：连续 %d 次失败后中止，没有继续跑完 5 镜"
          % fake.calls)
else:
    print("❌ 集成测试失败")

# 清理
shutil.rmtree(TMP, ignore_errors=True)
print("   临时目录已清理")
