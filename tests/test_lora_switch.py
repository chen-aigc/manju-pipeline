# -*- coding: utf-8 -*-
"""角色 LoRA 开关的回归测试。

为什么这几条值得单独测：
    1. 这是「随时可以关」的开关，关的时候必须真的让工作流退回原样 ——
       不能只是强度设 0（那样仍然要求 LoRA 文件存在）。
    2. 别人拿到这套代码时 assets/loras 里可能没有这个文件，
       所以默认必须是关的，不能让整个出图流程因为缺文件而崩。
    3. LoRA 只对 SD1.5 工作流有效；SDXL 工作流没有 LoraLoader 节点，
       这时候开关应该是「什么都不做」而不是报错。
"""
import copy
import json
from pathlib import Path

import pytest

from manju import image_gen as ig

ROOT = Path(__file__).resolve().parent.parent
WF_PATH = ROOT / "assets" / "workflow_api.json"


@pytest.fixture()
def wf():
    return json.loads(WF_PATH.read_text(encoding="utf-8"))


def _consumers(workflow, node_id):
    """找出所有引用了某个节点输出的地方。"""
    hits = []
    for nid, node in workflow.items():
        inputs = (node or {}).get("inputs") or {}
        for key, val in inputs.items():
            if isinstance(val, list) and len(val) == 2 \
                    and str(val[0]) == str(node_id):
                hits.append((nid, key, val[1]))
    return hits


class TestApplyLoraOn:
    def test_sets_name_and_strength(self, wf):
        out = ig.apply_lora(wf, "yuebai_v1.safetensors", 0.85)
        nid = ig.find_nodes(out, "LoraLoader")[0]
        inputs = out[nid]["inputs"]
        assert inputs["lora_name"] == "yuebai_v1.safetensors"
        assert inputs["strength_model"] == 0.85
        assert inputs["strength_clip"] == 0.85

    def test_strength_clamped(self, wf):
        """强度超过 1.5 会毁图，要夹住。"""
        out = ig.apply_lora(wf, "x.safetensors", 9.9)
        nid = ig.find_nodes(out, "LoraLoader")[0]
        assert out[nid]["inputs"]["strength_model"] == 1.5

    def test_default_strength(self, wf):
        out = ig.apply_lora(wf, "x.safetensors", None)
        nid = ig.find_nodes(out, "LoraLoader")[0]
        assert out[nid]["inputs"]["strength_model"] == 0.8

    def test_bad_strength_falls_back(self, wf):
        out = ig.apply_lora(wf, "x.safetensors", "不是数字")
        nid = ig.find_nodes(out, "LoraLoader")[0]
        assert out[nid]["inputs"]["strength_model"] == 0.8

    def test_does_not_mutate_input(self, wf):
        before = copy.deepcopy(wf)
        ig.apply_lora(wf, "x.safetensors", 0.8)
        assert wf == before, "apply_lora 不应该改动传进来的 workflow"


class TestApplyLoraOff:
    def test_empty_name_removes_node(self, wf):
        assert ig.find_nodes(wf, "LoraLoader"), "前置条件：原工作流应有 LoRA 节点"
        out = ig.apply_lora(wf, "", None)
        assert ig.find_nodes(out, "LoraLoader") == []

    def test_none_name_removes_node(self, wf):
        out = ig.apply_lora(wf, None, None)
        assert ig.find_nodes(out, "LoraLoader") == []

    def test_no_dangling_refs(self, wf):
        """关掉之后，不能有节点还指向已删除的 LoRA 节点 —— 否则 ComfyUI 会报错。"""
        out = ig.apply_lora(wf, "", None)
        lora_ids = {"20"} | set(ig.find_nodes(wf, "LoraLoader"))
        for nid, node in out.items():
            inputs = (node or {}).get("inputs") or {}
            for key, val in inputs.items():
                if isinstance(val, list) and len(val) == 2:
                    assert str(val[0]) not in lora_ids, (
                        "节点 %s 的 %s 还指向已删除的 LoRA 节点" % (nid, key))

    def test_consumers_rewired_to_upstream(self, wf):
        """关闭后 KSampler 的 model 和 CLIPTextEncode 的 clip 要接回 LoRA 的上游。"""
        orig = wf["20"]["inputs"]
        out = ig.apply_lora(wf, "", None)
        for nid in ig.find_nodes(out, "KSampler"):
            assert out[nid]["inputs"]["model"] == list(orig["model"])
        for nid in ig.find_nodes(out, "CLIPTextEncode"):
            assert out[nid]["inputs"]["clip"] == list(orig["clip"])

    def test_node_count_drops_by_one(self, wf):
        out = ig.apply_lora(wf, "", None)
        assert len(out) == len(wf) - 1


class TestNoLoraWorkflow:
    def test_workflow_without_lora_node_is_untouched(self):
        """SDXL 工作流没有 LoraLoader —— 开关应该什么都不做，不能报错。"""
        simple = {
            "1": {"class_type": "CheckpointLoaderSimple",
                  "inputs": {"ckpt_name": "x.safetensors"}},
            "6": {"class_type": "KSampler",
                  "inputs": {"model": ["1", 0], "seed": 1}},
        }
        out = ig.apply_lora(simple, "yuebai_v1.safetensors", 0.8)
        assert out == simple

    def test_empty_workflow(self):
        assert ig.apply_lora({}, "x", 0.8) == {}


class TestConfigDefaults:
    def test_default_off(self):
        """默认必须是关的：包里可能没有 LoRA 文件，开了会让出图报错。"""
        from manju import config

        # 只断言「默认值」这个语义：如果 .env 里显式配了就不测
        import os
        if os.environ.get("COMFY_LORA"):
            pytest.skip("环境里显式配了 COMFY_LORA，跳过默认值检查")
        assert str(getattr(config, "COMFY_LORA", "")).strip() == ""

    def test_strength_default(self):
        from manju import config

        st = float(getattr(config, "COMFY_LORA_STRENGTH", 0.8))
        assert 0.0 <= st <= 1.5


class TestSettingsExposed:
    def test_editable_contains_lora_keys(self):
        """两个键必须在 EDITABLE 里，否则设置页改不了、也就没法「随时关」。"""
        from manju.web import server

        assert "COMFY_LORA" in server.EDITABLE
        assert "COMFY_LORA_STRENGTH" in server.EDITABLE
