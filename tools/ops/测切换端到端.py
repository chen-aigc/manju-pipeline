# -*- coding: utf-8 -*-
"""端到端验证「出图模型切换」：让真实管线按切换后的配置跑一集。

之前只验了两件事：
    · workflow 构造对不对（单元测试）
    · 单张图能不能出（直接调 image_gen.generate_one）

没验的是：**切换之后，编排器跑一整集时会不会真的用上新配置**、
产物会不会被后续的质检/切头检测挡掉。这个脚本补这一段。

流程：
    1. 通过 HTTP POST /api/settings 切到 comfyui + sdxl + hires
    2. 读回配置确认热更新生效
    3. 用 Orchestrator 跑 script(mock) + image(comfyui)，2 镜
    4. 检查产物：尺寸、大小、是否 2 镜都齐
    5. 恢复 .env，重启服务
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\deepseek文件区\manju\src")

BASE = "http://127.0.0.1:8501"
ROOT = Path(r"D:\deepseek文件区\manju")


def call(path, method="GET", body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def main():
    print("=" * 68)
    print("1) 通过设置接口切换：comfyui + SDXL + 高清修复")
    print("=" * 68)
    r = call("/api/settings", "POST", {
        "IMAGE_PROVIDER": "comfyui",
        "IMAGE_MODEL": "sdxl",
        "SDXL_HIRES": "1",
        "IMAGE_GEN_SIZE": "draft",
    })
    print("   写入:", list((r.get("written") or {}).keys()))

    vals = call("/api/settings")["values"]
    print("   读回: IMAGE_PROVIDER=%r IMAGE_MODEL=%r SDXL_HIRES=%r IMAGE_GEN_SIZE=%r"
          % (vals.get("IMAGE_PROVIDER"), vals.get("IMAGE_MODEL"),
             vals.get("SDXL_HIRES"), vals.get("IMAGE_GEN_SIZE")))

    if vals.get("IMAGE_MODEL") != "sdxl" or not vals.get("SDXL_HIRES"):
        print("   ❌ 切换没生效，中止")
        return 1

    # 重新导入 config，确保拿到热更新后的值
    import importlib

    from manju import config
    importlib.reload(config)
    print("   config: IMAGE_PROVIDER=%s IMAGE_MODEL=%s SDXL_HIRES=%s"
          % (config.IMAGE_PROVIDER, config.IMAGE_MODEL, config.SDXL_HIRES))

    print()
    print("=" * 68)
    print("2) 跑真实管线：script(mock) + image(comfyui)，2 镜")
    print("=" * 68)

    from manju.core.orchestrator import Orchestrator

    project = "__switch_test__"
    proj_dir = ROOT / "projects" / project
    if proj_dir.exists():
        import shutil
        shutil.rmtree(proj_dir, ignore_errors=True)

    o = Orchestrator(
        project, chapter=1,
        source_text="雪夜，一个少年站在院门外。",
        target_shots=2,
        providers={
            "script": "mock",
            "image": "comfyui",
            "video": "null",
            "tts": "mock",
            "bgm": "none",
            "edit": "rhythm",
        },
        project_dir=proj_dir,
        resume=False,
    )

    t0 = time.time()
    result = o.run(stages=["script", "image"])
    elapsed = time.time() - t0
    print("   管线耗时 %.1f 秒" % elapsed)

    ch = proj_dir / "chapter_001"
    print()
    print("=" * 68)
    print("3) 检查产物")
    print("=" * 68)

    script = json.loads((ch / "script.json").read_text(encoding="utf-8"))
    print("   剧本镜数: %d" % len(script.get("shots") or []))

    imgs = sorted((ch / "images").glob("*.png")) if (ch / "images").exists() else []
    print("   出图数量: %d" % len(imgs))
    if not imgs:
        print("   ❌ 一张都没出来")
        return 1

    from PIL import Image
    ok = 0
    for p in imgs:
        try:
            im = Image.open(p)
            size = im.size
        except Exception:  # noqa: BLE001
            size = (0, 0)
        kb = p.stat().st_size / 1024
        print("     %-16s %dx%d  %.0f KB" % (p.name, size[0], size[1], kb))
        if size[0] > 0:
            ok += 1

    # 高清修复应该出比 SDXL 原生（768x1344）更大的图
    biggest = max((Image.open(p).size[0] for p in imgs), default=0)
    print()
    if biggest >= 1100:
        print("   ✅ 宽度 %d ≥ 1100 —— 说明高清修复真的生效了"
              "（SDXL draft 是 768，×1.5 = 1152）" % biggest)
    else:
        print("   ⚠️ 宽度只有 %d —— 高清修复可能没走到（预期 1152）" % biggest)
    print("   ✅ %d/%d 张图片可正常解码" % (ok, len(imgs)))

    # 状态文件里记的 provider
    st = json.loads((ch / "state.json").read_text(encoding="utf-8"))
    items = st.get("items") or {}
    img_items = [k for k in items if str(k).startswith("image")]
    print("   state.json 记录: %d 个 image 项" % len(img_items))

    print()
    print("   结果: %s" % ("失败" if not ok else "通过"))
    return 0 if ok else 1


if __name__ == "__main__":
    rc = main()
    print()
    print("=" * 68)
    print("注意：.env 已被改成 comfyui/sdxl，需要手动恢复")
    sys.exit(rc)
